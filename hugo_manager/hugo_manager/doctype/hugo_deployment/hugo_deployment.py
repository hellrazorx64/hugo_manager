import os
import secrets
import shutil
import stat
import subprocess
import tempfile
import urllib.parse
from pathlib import Path

import frappe
from frappe.model.document import Document
from frappe.utils import get_site_path, now_datetime

from hugo_manager.hugo_manager.hugo_engine import (
	apply_custom_fonts,
	apply_text_overrides,
	get_hugo_binary,
	get_site_workspace,
	slugify,
	sync_all_for_site,
)

CF_R2_CONTACT_FUNCTION = """// Cloudflare Pages Function: /api/contact
// Bindings required in Cloudflare Pages Settings:
//   - R2 Bucket Binding: FORMS_BUCKET
//   - Secret Env Var (optional): TURNSTILE_SECRET_KEY

export async function onRequestPost(context) {
  const { request, env } = context;
  try {
    const contentType = request.headers.get("content-type") || "";
    const payload = contentType.includes("application/json")
      ? await request.json()
      : Object.fromEntries((await request.formData()).entries());

    // Honeypot check
    if (payload._gotcha) {
      return Response.json({ ok: true });
    }

    // Optional Cloudflare Turnstile verification
    if (env.TURNSTILE_SECRET_KEY) {
      const token = payload["cf-turnstile-response"] || payload.turnstile_token;
      if (!token) {
        return Response.json({ ok: false, error: "Missing Turnstile token" }, { status: 400 });
      }
      const verifyRes = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ secret: env.TURNSTILE_SECRET_KEY, response: token }),
      });
      const verify = await verifyRes.json();
      if (!verify.success) {
        return Response.json({ ok: false, error: "Bot verification failed" }, { status: 403 });
      }
    }

    const id = crypto.randomUUID();
    const ts = new Date().toISOString().replace(/[:.]/g, "-");
    const key = `pending/${ts}_${id}.json`;

    const record = {
      id,
      received_at: new Date().toISOString(),
      source_url: request.headers.get("referer") || "",
      payload,
    };

    if (!env.FORMS_BUCKET) {
      return Response.json({ ok: false, error: "FORMS_BUCKET R2 binding not configured" }, { status: 500 });
    }

    await env.FORMS_BUCKET.put(key, JSON.stringify(record, null, 2), {
      httpMetadata: { contentType: "application/json" },
    });

    return Response.json({ ok: true, id });
  } catch (err) {
    return Response.json({ ok: false, error: err.message }, { status: 500 });
  }
}
"""


CF_WORKER_ENTRY = """// Cloudflare Worker (Static Assets + /api/contact -> R2 FORMS_BUCKET)
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/contact" && request.method === "POST") {
      try {
        const ct = request.headers.get("content-type") || "";
        const payload = ct.includes("application/json")
          ? await request.json()
          : Object.fromEntries((await request.formData()).entries());

        if (payload._gotcha) return Response.json({ ok: true });

        if (env.TURNSTILE_SECRET_KEY) {
          const token = payload["cf-turnstile-response"] || payload.turnstile_token;
          if (!token) return Response.json({ ok: false, error: "Missing Turnstile token" }, { status: 400 });
          const v = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
            method: "POST",
            headers: { "Content-Type": "application/x-www-form-urlencoded" },
            body: new URLSearchParams({ secret: env.TURNSTILE_SECRET_KEY, response: token }),
          }).then(r => r.json());
          if (!v.success) return Response.json({ ok: false, error: "Bot verification failed" }, { status: 403 });
        }

        if (!env.FORMS_BUCKET) {
          return Response.json({ ok: false, error: "FORMS_BUCKET R2 binding not configured" }, { status: 500 });
        }

        const id = crypto.randomUUID();
        const ts = new Date().toISOString().replace(/[:.]/g, "-");
        await env.FORMS_BUCKET.put(`pending/${ts}_${id}.json`, JSON.stringify({
          id,
          received_at: new Date().toISOString(),
          source_url: request.headers.get("referer") || "",
          payload,
        }, null, 2), { httpMetadata: { contentType: "application/json" } });

        return Response.json({ ok: true, id });
      } catch (err) {
        return Response.json({ ok: false, error: err.message }, { status: 500 });
      }
    }
    return env.ASSETS.fetch(request);
  }
};
"""


class HugoDeployment(Document):
	pass


def _get_deployment_dist(deployment_name: str) -> Path:
	return Path(get_site_path("private", "files", "hugo_deployments", slugify(deployment_name), "dist")).resolve()


@frappe.whitelist()
def build_deployment(name: str) -> dict:
	doc = frappe.get_doc("Hugo Deployment", name)
	dist_dir = _get_deployment_dist(doc.deployment_name)
	if dist_dir.exists():
		shutil.rmtree(dist_dir)
	dist_dir.mkdir(parents=True, exist_ok=True)

	base_domain = (doc.production_base_url or "").rstrip("/")
	host_target = doc.get("host_target") or "Cloudflare Workers (Static Assets)"
	use_public_subdir = host_target in ("Cloudflare Workers (Static Assets)", "Cloudflare Pages")
	static_root = (dist_dir / "public") if use_public_subdir else dist_dir
	static_root.mkdir(parents=True, exist_ok=True)
	logs = [f"Host Compatibility: {host_target}"]

	# Sort so root '/' builds first, then subpaths like '/vpn'
	ordered_sites = sorted(doc.sites, key=lambda r: (0 if (r.mount_path or "/").strip("/") == "" else 1, r.mount_path or ""))

	for row in ordered_sites:
		site_doc = frappe.get_doc("Hugo Site", row.hugo_site)
		sync_all_for_site(site_doc)
		workspace = get_site_workspace(site_doc.site_name)
		hugo_bin = get_hugo_binary(site_doc)

		clean_mount = (row.mount_path or "/").strip("/")
		target_dir = (static_root / clean_mount) if clean_mount else static_root
		target_dir.mkdir(parents=True, exist_ok=True)

		site_base_url = f"{base_domain}/{clean_mount}/" if clean_mount else f"{base_domain}/"
		cmd = [hugo_bin, "--minify", "--baseURL", site_base_url, "-d", str(target_dir)]
		if row.include_drafts:
			cmd.append("-D")

		proc = subprocess.run(cmd, cwd=str(workspace), capture_output=True, text=True, timeout=120)
		logs.append(f"=== {site_doc.site_name} -> /{clean_mount} ({site_base_url}) ===")
		logs.append(proc.stdout.strip())
		if proc.returncode != 0:
			logs.append(proc.stderr.strip())
			doc.db_set({"last_status": "Failed", "last_deployed_on": now_datetime(), "last_log": "\n".join(logs)})
			frappe.db.commit()
			frappe.throw(f"Build failed for {site_doc.site_name}:\n{proc.stderr}")
		apply_text_overrides(site_doc, target_dir)
		apply_custom_fonts(site_doc, target_dir, site_base_url)

	if host_target == "Cloudflare Workers (Static Assets)":
		worker_name = slugify(doc.deployment_name)
		wrangler_cfg = [
			"{",
			f'  "name": "{worker_name}",',
			'  "compatibility_date": "2026-01-01",',
		]
		if doc.include_cf_r2_function:
			(dist_dir / "worker.js").write_text(CF_WORKER_ENTRY, encoding="utf-8")
			wrangler_cfg.append('  "main": "./worker.js",')
			wrangler_cfg.append('  "assets": { "directory": "./public", "binding": "ASSETS" }')
			logs.append("=== Added Cloudflare Worker (worker.js + wrangler.jsonc) ===")
		else:
			wrangler_cfg.append('  "assets": { "directory": "./public" }')
			logs.append("=== Added Cloudflare Workers Static Assets config (wrangler.jsonc) ===")
		wrangler_cfg.append("}")
		(dist_dir / "wrangler.jsonc").write_text("\n".join(wrangler_cfg) + "\n", encoding="utf-8")
	elif host_target == "Cloudflare Pages" and doc.include_cf_r2_function:
		fn_dir = dist_dir / "functions" / "api"
		fn_dir.mkdir(parents=True, exist_ok=True)
		(fn_dir / "contact.js").write_text(CF_R2_CONTACT_FUNCTION, encoding="utf-8")
		logs.append("=== Added Cloudflare Pages Function: functions/api/contact.js ===")
	elif host_target == "GitHub Pages / Static Root":
		(dist_dir / ".nojekyll").write_text("", encoding="utf-8")

	doc.db_set(
		{
			"last_status": "Built",
			"last_deployed_on": now_datetime(),
			"output_path": str(dist_dir),
			"last_log": "\n".join(logs),
		}
	)
	frappe.db.commit()
	return {"success": True, "output_path": str(dist_dir), "log": "\n".join(logs)}


@frappe.whitelist()
def download_deployment_zip(name: str):
	res = build_deployment(name)
	dist_dir = Path(res["output_path"])
	zip_base = dist_dir.parent / f"{slugify(name)}-production"
	zip_path = Path(shutil.make_archive(str(zip_base), "zip", root_dir=str(dist_dir)))

	frappe.response["type"] = "binary"
	frappe.response["filename"] = zip_path.name
	frappe.response["filecontent"] = zip_path.read_bytes()


def _shred_file(path: Path):
	try:
		if path.is_file():
			size = path.stat().st_size
			with open(path, "wb") as f:
				f.write(os.urandom(max(size, 64)))
				f.flush()
				os.fsync(f.fileno())
			path.unlink(missing_ok=True)
	except Exception:
		pass


@frappe.whitelist()
def generate_deploy_key(name: str, use_passphrase: int = 1, store_passphrase: int = 1) -> dict:
	doc = frappe.get_doc("Hugo Deployment", name)
	use_pp = bool(int(use_passphrase))
	store_pp = bool(int(store_passphrase))
	passphrase = secrets.token_urlsafe(32) if use_pp else ""
	with tempfile.TemporaryDirectory(prefix="hugo_keygen_") as tmpdir:
		os.chmod(tmpdir, stat.S_IRWXU)
		key_path = Path(tmpdir) / "id_ed25519"
		cmd = [
			"ssh-keygen",
			"-t", "ed25519",
			"-o",
			"-a", "100",
			"-N", passphrase,
			"-C", f"hugo-manager-{slugify(doc.deployment_name)}",
			"-f", str(key_path),
		]
		proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
		if proc.returncode != 0:
			frappe.throw(f"ssh-keygen failed:\n{proc.stderr or proc.stdout}")

		fp = subprocess.run(
			["ssh-keygen", "-lf", str(key_path), "-E", "sha256"],
			capture_output=True,
			text=True,
			timeout=10,
		).stdout.strip()

		priv_key = key_path.read_text(encoding="utf-8")
		pub_key = (Path(tmpdir) / "id_ed25519.pub").read_text(encoding="utf-8").strip()
		_shred_file(key_path)

	doc.ssh_private_key = priv_key
	doc.ssh_passphrase = passphrase if (use_pp and store_pp) else ""
	doc.ssh_public_key = pub_key
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return {
		"success": True,
		"public_key": pub_key,
		"fingerprint": fp,
		"one_time_passphrase": passphrase if (use_pp and not store_pp) else "",
	}


@frappe.whitelist()
def push_deployment_to_git(name: str, runtime_passphrase: str | None = None, commit_message: str | None = None) -> dict:
	doc = frappe.get_doc("Hugo Deployment", name)
	if not doc.git_repo_url:
		frappe.throw("Please set a Git Repo URL on this Hugo Deployment first.")

	res = build_deployment(name)
	dist_dir = Path(res["output_path"])
	branch = (doc.git_branch or "main").strip()

	remote_url = doc.git_repo_url.strip()
	token = doc.get_password("git_token", raise_exception=False)
	ssh_key = doc.get_password("ssh_private_key", raise_exception=False)
	ssh_pass = runtime_passphrase or doc.get_password("ssh_passphrase", raise_exception=False)

	if token and remote_url.startswith("https://"):
		parsed = urllib.parse.urlparse(remote_url)
		remote_url = parsed._replace(netloc=f"x-access-token:{token}@{parsed.netloc}").geturl()

	env = os.environ.copy()
	tmpdir = None
	key_file = None
	try:
		if ssh_key:
			tmpdir = tempfile.mkdtemp(prefix="hugo_ssh_")
			os.chmod(tmpdir, stat.S_IRWXU)
			key_file = Path(tmpdir) / "deploy_key"
			key_file.write_text(ssh_key.strip() + "\n", encoding="utf-8")
			os.chmod(key_file, stat.S_IRUSR | stat.S_IWUSR)

			env["GIT_SSH_COMMAND"] = (
				f"ssh -i {key_file} -o IdentitiesOnly=yes -o PasswordAuthentication=no "
				f"-o ForwardAgent=no -o ForwardX11=no -o StrictHostKeyChecking=accept-new"
			)
			if ssh_pass:
				askpass = Path(tmpdir) / "askpass.sh"
				askpass.write_text("#!/bin/sh\necho \"$HUGO_SSH_PASS\"\n", encoding="utf-8")
				os.chmod(askpass, stat.S_IRWXU)
				env["HUGO_SSH_PASS"] = ssh_pass
				env["SSH_ASKPASS"] = str(askpass)
				env["SSH_ASKPASS_REQUIRE"] = "force"
				env["DISPLAY"] = ":0"

		def _git(*args):
			p = subprocess.run(["git", *args], cwd=str(dist_dir), env=env, capture_output=True, text=True, timeout=120)
			if p.returncode != 0:
				frappe.throw(f"git {' '.join(args)} failed:\n{p.stderr or p.stdout}")
			return p.stdout.strip()

		_git("init", "-b", branch)
		_git("config", "user.name", "Hugo Manager")
		_git("config", "user.email", "hugo-manager@frappe.local")
		_git("add", "-A")
		msg = (commit_message or "").strip() or f"Deploy {doc.deployment_name} ({now_datetime()})"
		_git("commit", "-m", msg)
		_git("push", "-f", remote_url, f"{branch}:{branch}")
	finally:
		if key_file:
			_shred_file(key_file)
		if tmpdir and os.path.isdir(tmpdir):
			shutil.rmtree(tmpdir, ignore_errors=True)

	doc.db_set({"last_status": "Pushed", "last_deployed_on": now_datetime()})
	frappe.db.commit()
	return {"success": True, "branch": branch}
