import datetime
import hashlib
import hmac
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET

import frappe
import requests
from frappe.model.document import Document
from frappe.utils import get_datetime, now_datetime


DAY_MAP = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


class CloudContainer(Document):
	def validate(self):
		if self.provider == "Cloudflare R2" and self.account_id and not self.endpoint_url:
			self.endpoint_url = f"https://{self.account_id.strip()}.r2.cloudflarestorage.com"
		if not self.region:
			self.region = "auto"

	def _get_endpoint(self):
		endpoint = (self.endpoint_url or "").strip().rstrip("/")
		if not endpoint and self.provider == "Cloudflare R2" and self.account_id:
			endpoint = f"https://{self.account_id.strip()}.r2.cloudflarestorage.com"
		if not endpoint:
			frappe.throw("Please set either Cloudflare Account ID or S3 Endpoint URL.")
		return endpoint

	def _s3_request(self, method, key="", query_params=None, body=b"", content_type=None):
		"""Minimal AWS SigV4 S3/R2 client with zero external dependencies."""
		access_key = (self.access_key_id or "").strip()
		secret_key = self.get_password("secret_access_key") if self.secret_access_key else ""
		if not access_key or not secret_key:
			frappe.throw("Access Key ID and Secret Access Key are required.")

		endpoint = self._get_endpoint()
		parsed = urllib.parse.urlparse(endpoint)
		host = parsed.netloc
		region = (self.region or "auto").strip()
		service = "s3"

		clean_key = key.lstrip("/")
		canonical_uri = f"/{urllib.parse.quote(self.bucket_name.strip(), safe='')}"
		if clean_key:
			canonical_uri += "/" + "/".join(urllib.parse.quote(p, safe="") for p in clean_key.split("/"))

		query_params = query_params or {}
		sorted_qs = sorted((str(k), str(v)) for k, v in query_params.items())
		canonical_querystring = "&".join(
			f"{urllib.parse.quote(k, safe='')}={urllib.parse.quote(v, safe='')}" for k, v in sorted_qs
		)

		now = datetime.datetime.now(datetime.timezone.utc)
		amz_date = now.strftime("%Y%m%dT%H%M%SZ")
		date_stamp = now.strftime("%Y%m%d")

		if isinstance(body, str):
			body = body.encode("utf-8")
		payload_hash = hashlib.sha256(body).hexdigest()

		headers = {
			"host": host,
			"x-amz-content-sha256": payload_hash,
			"x-amz-date": amz_date,
		}
		if content_type:
			headers["content-type"] = content_type

		signed_headers = ";".join(sorted(headers.keys()))
		canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted(headers.keys()))

		canonical_request = "\n".join(
			[method, canonical_uri, canonical_querystring, canonical_headers, signed_headers, payload_hash]
		)

		credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
		string_to_sign = "\n".join(
			[
				"AWS4-HMAC-SHA256",
				amz_date,
				credential_scope,
				hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
			]
		)

		def _sign(k, msg):
			return hmac.new(k, msg.encode("utf-8"), hashlib.sha256).digest()

		k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
		k_region = _sign(k_date, region)
		k_service = _sign(k_region, service)
		k_signing = _sign(k_service, "aws4_request")
		signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

		auth_header = (
			f"AWS4-HMAC-SHA256 Credential={access_key}/{credential_scope}, "
			f"SignedHeaders={signed_headers}, Signature={signature}"
		)

		req_headers = {
			"x-amz-content-sha256": payload_hash,
			"x-amz-date": amz_date,
			"Authorization": auth_header,
		}
		if content_type:
			req_headers["Content-Type"] = content_type

		url = f"{parsed.scheme}://{host}{canonical_uri}"
		if canonical_querystring:
			url += f"?{canonical_querystring}"

		resp = requests.request(method, url, headers=req_headers, data=body, timeout=20)
		if resp.status_code >= 400:
			frappe.throw(f"R2/S3 {method} {clean_key or '/'} failed ({resp.status_code}): {resp.text[:400]}")
		return resp

	def list_keys(self, prefix=""):
		params = {"list-type": "2"}
		if prefix:
			params["prefix"] = prefix
		resp = self._s3_request("GET", query_params=params)
		root = ET.fromstring(resp.text)
		ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
		keys = []
		for el in root.findall(".//s3:Contents/s3:Key", ns):
			if el.text:
				keys.append(el.text)
		if not keys:
			for el in root.iter():
				if el.tag.endswith("Key") and el.text:
					keys.append(el.text)
		return keys

	def put_json(self, key, data):
		payload = json.dumps(data, indent=2, default=str)
		self._s3_request("PUT", key=key, body=payload, content_type="application/json")

	def get_json(self, key):
		resp = self._s3_request("GET", key=key)
		return json.loads(resp.text)

	def delete_key(self, key):
		self._s3_request("DELETE", key=key)

	def build_availability_payload(self):
		"""Compute open booking slots from ERPNext Events for the configured lookahead window."""
		duration = int(self.slot_duration_minutes or 60)
		spacing = max(0, int(self.slot_spacing_minutes or 0))
		step = duration + spacing
		lookahead = int(self.lookahead_days or 14)
		start_h, start_m = [int(x) for x in (self.working_hours_start or "09:00").split(":")]
		end_h, end_m = [int(x) for x in (self.working_hours_end or "17:00").split(":")]

		allowed_days = {
			DAY_MAP[d.strip().lower()[:3]]
			for d in (self.working_days or "Mon,Tue,Wed,Thu,Fri").split(",")
			if d.strip().lower()[:3] in DAY_MAP
		}

		now = now_datetime()
		window_end = now + datetime.timedelta(days=lookahead)

		events = frappe.get_all(
			"Event",
			filters={
				"status": ["!=", "Cancelled"],
				"starts_on": ["<=", window_end],
			},
			fields=["starts_on", "ends_on", "all_day"],
		)

		busy_ranges = []
		buffer_td = datetime.timedelta(minutes=spacing)
		for ev in events:
			s = get_datetime(ev.starts_on)
			e = get_datetime(ev.ends_on) if ev.ends_on else s + datetime.timedelta(minutes=duration)
			if ev.all_day:
				s = s.replace(hour=0, minute=0, second=0)
				e = s + datetime.timedelta(days=1)
				busy_ranges.append((s, e))
			else:
				busy_ranges.append((s - buffer_td, e + buffer_td))

		# Build per-weekday open windows: weekday_int -> list of (start_time, end_time)
		def _parse_hm(val, fallback):
			try:
				h, m = [int(x) for x in (val or fallback).strip().split(":")[:2]]
				return datetime.time(h, m)
			except Exception:
				h, m = [int(x) for x in fallback.split(":")]
				return datetime.time(h, m)

		weekly_rows = getattr(self, "weekly_schedule", None) or []
		day_windows = {}
		if weekly_rows:
			for row in weekly_rows:
				if not row.enabled:
					continue
				wd = DAY_MAP.get((row.day_of_week or "").strip().lower()[:3])
				if wd is not None:
					day_windows.setdefault(wd, []).append(
						(_parse_hm(row.start_time, "09:00"), _parse_hm(row.end_time, "17:00"))
					)
		else:
			default_start = _parse_hm(self.working_hours_start, "09:00")
			default_end = _parse_hm(self.working_hours_end, "17:00")
			for d in (self.working_days or "Mon,Tue,Wed,Thu,Fri").split(","):
				wd = DAY_MAP.get(d.strip().lower()[:3])
				if wd is not None:
					day_windows.setdefault(wd, []).append((default_start, default_end))

		# Build recurring off-time blocks: list of (weekday_or_None, start_time, end_time)
		off_blocks = []
		for row in getattr(self, "off_times", None) or []:
			d_str = (row.day_of_week or "All Days").strip().lower()
			wd = None if d_str.startswith("all") else DAY_MAP.get(d_str[:3])
			off_blocks.append((wd, _parse_hm(row.start_time, "12:00"), _parse_hm(row.end_time, "13:00")))

		days_output = []
		today = now.date()
		for offset in range(lookahead):
			day = today + datetime.timedelta(days=offset)
			wd = day.weekday()
			windows = day_windows.get(wd)
			if not windows:
				continue

			day_off_ranges = [
				(datetime.datetime.combine(day, o_start), datetime.datetime.combine(day, o_end))
				for o_wd, o_start, o_end in off_blocks
				if o_wd is None or o_wd == wd
			]

			slots = []
			for w_start, w_end in windows:
				cursor = datetime.datetime.combine(day, w_start)
				window_end_dt = datetime.datetime.combine(day, w_end)

				while cursor + datetime.timedelta(minutes=duration) <= window_end_dt:
					slot_end = cursor + datetime.timedelta(minutes=duration)
					if cursor > now + datetime.timedelta(minutes=30):
						overlaps_event = any(cursor < b_end and slot_end > b_start for b_start, b_end in busy_ranges)
						overlaps_off = any(cursor < o_end and slot_end > o_start for o_start, o_end in day_off_ranges)
						if not overlaps_event and not overlaps_off:
							slots.append(
								{
									"start": cursor.strftime("%H:%M"),
									"end": slot_end.strftime("%H:%M"),
									"iso_start": cursor.isoformat(),
									"iso_end": slot_end.isoformat(),
								}
							)
					cursor = cursor + datetime.timedelta(minutes=step)

			if slots:
				days_output.append({"date": day.isoformat(), "slots": slots})

		return {
			"generated_at": now.isoformat(),
			"timezone": frappe.utils.get_system_timezone(),
			"slot_duration_minutes": duration,
			"slot_spacing_minutes": spacing,
			"days": days_output,
		}

	@frappe.whitelist()
	def test_connection(self):
		keys = self.list_keys()
		self.db_set("last_sync_status", "Connected")
		self.db_set("last_synced_on", now_datetime())
		self.db_set("last_sync_log", f"Connection OK. Found {len(keys)} object(s) in bucket '{self.bucket_name}'.")
		return {"ok": True, "object_count": len(keys), "sample_keys": keys[:10]}

	@frappe.whitelist()
	def push_availability(self):
		payload = self.build_availability_payload()
		key = (self.availability_key or "availability.json").lstrip("/")
		self.put_json(key, payload)
		total_slots = sum(len(d["slots"]) for d in payload["days"])
		self.db_set("last_sync_status", "Availability Pushed")
		self.db_set("last_synced_on", now_datetime())
		self.db_set("last_sync_log", f"Uploaded {key} with {total_slots} open slot(s) across {len(payload['days'])} day(s).")
		return {"ok": True, "key": key, "days": len(payload["days"]), "slots": total_slots}

	@frappe.whitelist()
	def pull_pending_leads(self):
		"""Pull enabled purposes: configured Forms table, default Contact prefix, and Scheduling bookings."""
		processed_prefix = (self.processed_prefix or "processed/").rstrip("/")
		failed_prefix = (self.failed_prefix or "failed/").rstrip("/")

		# Build list of (prefix, context_dict) to poll
		sources = []
		if getattr(self, "enable_form", 1):
			for row in getattr(self, "forms", None) or []:
				fkey = (row.form_key or "").strip()
				pref = (row.pending_prefix or (f"forms/{fkey}/pending/" if fkey else "")).strip().lstrip("/")
				if pref and not pref.endswith("/"):
					pref += "/"
				if pref:
					sources.append(
						(
							pref,
							{
								"kind": "form",
								"form_label": row.form_label or fkey or "Website Form",
								"target_doctype": row.target_doctype or "Lead",
								"determining_field": row.determining_field or "custom_intake_form",
								"determining_value": row.determining_value or row.form_label or fkey or "Website Form",
								"auto_create_contact": bool(row.auto_create_contact),
							},
						)
					)
			default_form_pref = (getattr(self, "form_pending_prefix", None) or "leads/pending/").strip().lstrip("/")
			if default_form_pref and not default_form_pref.endswith("/"):
				default_form_pref += "/"
			if default_form_pref:
				sources.append(
					(
						default_form_pref,
						{
							"kind": "form",
							"form_label": "Contact Form",
							"target_doctype": "Lead",
							"determining_field": "custom_intake_form",
							"determining_value": "Contact Form",
							"auto_create_contact": False,
						},
					)
				)

		if getattr(self, "enable_scheduling", 1):
			sched_pref = (self.pending_prefix or "bookings/pending/").strip().lstrip("/")
			if sched_pref and not sched_pref.endswith("/"):
				sched_pref += "/"
			if sched_pref:
				sources.append(
					(
						sched_pref,
						{
							"kind": "booking",
							"form_label": "Appointment Booking",
							"target_doctype": getattr(self, "booking_target_doctype", None) or "Lead",
							"determining_field": getattr(self, "booking_determining_field", None) or "custom_intake_form",
							"determining_value": getattr(self, "booking_determining_value", None) or "Appointment Booking",
							"auto_create_contact": getattr(self, "booking_contact_creation", "Only on Accept")
							== "Immediately on Pull",
						},
					)
				)

		imported = 0
		failed = 0
		seen_keys = set()
		polled_prefixes = []

		for prefix, ctx in sources:
			if prefix not in polled_prefixes:
				polled_prefixes.append(prefix)
			keys = [k for k in self.list_keys(prefix=prefix) if k.endswith(".json")]
			for key in keys:
				if key in seen_keys:
					continue
				seen_keys.add(key)
				filename = key.split("/")[-1]
				try:
					data = self.get_json(key)
					self._import_booking_record(data, ctx=ctx)
					if processed_prefix:
						self.put_json(f"{processed_prefix}/{filename}", data)
					self.delete_key(key)
					imported += 1
				except Exception as e:
					failed += 1
					frappe.log_error(frappe.get_traceback(), f"Cloud Container Pull Error: {key}")
					try:
						self.put_json(f"{failed_prefix}/{filename}", {"error": str(e), "key": key})
						self.delete_key(key)
					except Exception:
						pass

		status = f"Pulled {imported} item(s)" + (f", {failed} failed" if failed else "")
		self.db_set("last_sync_status", status)
		self.db_set("last_synced_on", now_datetime())
		self.db_set("last_sync_log", f"{status} from {', '.join(polled_prefixes)}.")
		return {"ok": True, "imported": imported, "failed": failed}

	def _import_booking_record(self, data, ctx=None):
		ctx = ctx or {}
		name = (data.get("name") or data.get("full_name") or "Website Visitor").strip()
		email = (data.get("email") or "").strip()
		phone = (data.get("phone") or "").strip()
		notes = (data.get("notes") or data.get("message") or "").strip()
		site = (data.get("site") or "").strip()
		iso_start = data.get("iso_start") or data.get("starts_on")
		iso_end = data.get("iso_end") or data.get("ends_on")

		intake_form = ctx.get("form_label") or (
			"Appointment Booking" if iso_start else (data.get("form_key") or "Contact Form")
		)

		lead_dict = {
			"doctype": "Lead",
			"first_name": name,
			"email_id": email or None,
			"mobile_no": phone or None,
			"notes": [{"note": notes}] if notes else [],
		}

		lead_meta = frappe.get_meta("Lead")
		det_field = (ctx.get("determining_field") or "custom_intake_form").strip()
		det_val = ctx.get("determining_value") or intake_form
		if det_field and lead_meta.has_field(det_field):
			lead_dict[det_field] = det_val
		if lead_meta.has_field("custom_intake_form") and "custom_intake_form" not in lead_dict:
			lead_dict["custom_intake_form"] = intake_form
		if lead_meta.has_field("custom_source_site") and site:
			lead_dict["custom_source_site"] = site

		lead = frappe.get_doc(lead_dict)
		lead.insert(ignore_permissions=True)

		# Always match existing Contact by email/phone; only create new if configured
		contact_name = _link_or_create_contact(
			lead,
			name=name,
			email=email,
			phone=phone,
			auto_create=bool(ctx.get("auto_create_contact")),
		)
		if contact_name and lead_meta.has_field("custom_contact"):
			lead.db_set("custom_contact", contact_name, update_modified=False)

		if iso_start:
			participants = [{"reference_doctype": "Lead", "reference_docname": lead.name}]
			if contact_name:
				participants.append({"reference_doctype": "Contact", "reference_docname": contact_name})
			event = frappe.get_doc(
				{
					"doctype": "Event",
					"subject": f"[Pending] Booking: {name}",
					"status": "Open",
					"starts_on": get_datetime(iso_start),
					"ends_on": get_datetime(iso_end) if iso_end else None,
					"description": f"Lead: {lead.name}\nEmail: {email}\nPhone: {phone}\n\n{notes}",
					"event_participants": participants,
				}
			)
			event.insert(ignore_permissions=True)


def _normalize_phone(phone):
	return re.sub(r"\D+", "", phone or "")


@frappe.whitelist()
def get_doctype_fields(doctype="Lead"):
	"""Return selectable fieldnames for a given DocType (Data, Select, Link, Small Text)."""
	if not doctype or not frappe.db.exists("DocType", doctype):
		return []
	meta = frappe.get_meta(doctype)
	allowed = {"Data", "Select", "Link", "Small Text", "Autocomplete"}
	return sorted(
		[f.fieldname for f in meta.fields if f.fieldtype in allowed and f.fieldname]
	)


@frappe.whitelist()
def get_determining_field_values(doctype="Lead", fieldname=""):
	"""Return selectable values for a given field on a DocType (Select options, Link records, or distinct Data values)."""
	if not doctype or not fieldname or not frappe.db.exists("DocType", doctype):
		return []
	meta = frappe.get_meta(doctype)
	df = meta.get_field(fieldname)
	if not df:
		return []

	if df.fieldtype == "Select":
		return [opt.strip() for opt in (df.options or "").split("\n") if opt.strip()]

	if df.fieldtype == "Link" and df.options and frappe.db.exists("DocType", df.options):
		return frappe.get_all(df.options, pluck="name", order_by="name asc", limit_page_length=200)

	# For Data / Autocomplete fields, return distinct existing values from the table
	try:
		rows = frappe.get_all(
			doctype,
			fields=[fieldname],
			distinct=True,
			limit_page_length=100,
		)
		vals = sorted({str(r.get(fieldname)).strip() for r in rows if r.get(fieldname)})
		return vals
	except Exception:
		return []


def _find_existing_contact(email="", phone=""):
	"""Find an existing Contact by email (exact, case-insensitive) or normalized phone digits."""
	email = (email or "").strip().lower()
	if email:
		match = frappe.db.get_value("Contact Email", {"email_id": email}, "parent")
		if match:
			return match
		match = frappe.db.get_value("Contact", {"email_id": email}, "name")
		if match:
			return match

	digits = _normalize_phone(phone)
	if len(digits) >= 7:
		tail = digits[-10:]
		for row in frappe.get_all("Contact Phone", fields=["parent", "phone"]):
			if _normalize_phone(row.phone).endswith(tail):
				return row.parent
	return None


def _link_or_create_contact(lead, name="", email="", phone="", auto_create=False):
	"""Link an existing Contact to the Lead, or create one if auto_create=True."""
	contact_name = _find_existing_contact(email=email, phone=phone)
	if contact_name:
		contact = frappe.get_doc("Contact", contact_name)
		already_linked = any(
			l.link_doctype == "Lead" and l.link_name == lead.name for l in (contact.links or [])
		)
		if not already_linked:
			contact.append("links", {"link_doctype": "Lead", "link_name": lead.name})
			contact.save(ignore_permissions=True)
		return contact.name

	if not auto_create:
		return None

	parts = (name or "Website Visitor").strip().split(" ", 1)
	contact = frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": parts[0],
			"last_name": parts[1] if len(parts) > 1 else "",
			"email_ids": [{"email_id": email, "is_primary": 1}] if email else [],
			"phone_nos": [{"phone": phone, "is_primary_mobile_no": 1}] if phone else [],
			"links": [{"link_doctype": "Lead", "link_name": lead.name}],
		}
	)
	contact.insert(ignore_permissions=True)
	return contact.name


def _format_ics_dt(dt):
	return get_datetime(dt).strftime("%Y%m%dT%H%M%S")


@frappe.whitelist()
def accept_booking_event(event_name):
	"""Accept a pending booking Event, send confirmation + .ics email, and keep slot reserved."""
	event = frappe.get_doc("Event", event_name)
	if event.subject.startswith("[Pending]"):
		event.subject = event.subject.replace("[Pending]", "", 1).strip()
	event.status = "Open"
	event.save(ignore_permissions=True)

	# Try to link/create Contact on Accept if configured, and email the linked Lead
	recipient = None
	lead_name = None
	for p in event.event_participants or []:
		if p.reference_doctype == "Lead" and p.reference_docname:
			lead_name = p.reference_docname
			recipient = frappe.db.get_value("Lead", lead_name, "email_id")
			break

	if lead_name:
		should_create = frappe.db.exists(
			"Cloud Container",
			{"is_active": 1, "enable_scheduling": 1, "booking_contact_creation": "Only on Accept"},
		)
		lead = frappe.get_doc("Lead", lead_name)
		contact_name = _link_or_create_contact(
			lead,
			name=lead.lead_name or lead.first_name or "",
			email=lead.email_id or "",
			phone=lead.mobile_no or lead.phone or "",
			auto_create=bool(should_create),
		)
		if contact_name and frappe.get_meta("Lead").has_field("custom_contact"):
			lead.db_set("custom_contact", contact_name, update_modified=False)

	emailed = False
	if recipient:
		start_str = _format_ics_dt(event.starts_on)
		end_dt = event.ends_on or (get_datetime(event.starts_on) + datetime.timedelta(hours=1))
		end_str = _format_ics_dt(end_dt)
		gcal_url = (
			"https://calendar.google.com/calendar/render?"
			+ urllib.parse.urlencode(
				{
					"action": "TEMPLATE",
					"text": event.subject,
					"dates": f"{start_str}/{end_str}",
					"details": event.description or "",
				}
			)
		)
		ics_content = "\r\n".join(
			[
				"BEGIN:VCALENDAR",
				"VERSION:2.0",
				"BEGIN:VEVENT",
				f"DTSTART:{start_str}",
				f"DTEND:{end_str}",
				f"SUMMARY:{event.subject}",
				"END:VEVENT",
				"END:VCALENDAR",
			]
		)
		try:
			frappe.sendmail(
				recipients=[recipient],
				subject=f"Confirmed: {event.subject}",
				message=(
					f"<p>Your appointment <strong>{event.subject}</strong> is confirmed for "
					f"<strong>{event.starts_on}</strong>.</p>"
					f'<p><a href="{gcal_url}">Add to Google Calendar</a> (or open the attached .ics file).</p>'
				),
				attachments=[{"fname": "appointment.ics", "fcontent": ics_content}],
			)
			emailed = True
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"Booking Confirmation Email Failed: {event.name}")

	return {"ok": True, "event": event.name, "emailed": emailed}


@frappe.whitelist()
def reject_booking_event(event_name):
	"""Reject a pending booking Event, cancel it, and re-push availability.json to free the slot."""
	event = frappe.get_doc("Event", event_name)
	event.status = "Cancelled"
	if event.subject.startswith("[Pending]"):
		event.subject = event.subject.replace("[Pending]", "[Rejected]", 1).strip()
	event.save(ignore_permissions=True)

	refreshed = []
	for name in frappe.get_all("Cloud Container", filters={"is_active": 1}, pluck="name"):
		try:
			doc = frappe.get_doc("Cloud Container", name)
			doc.push_availability()
			refreshed.append(name)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"Availability Re-Push Failed: {name}")

	return {"ok": True, "event": event.name, "containers_refreshed": refreshed}


def sync_all_active_containers():
	"""Scheduled job: pull pending leads/bookings and refresh availability.json."""
	for name in frappe.get_all(
		"Cloud Container", filters={"is_active": 1, "auto_sync_enabled": 1}, pluck="name"
	):
		try:
			doc = frappe.get_doc("Cloud Container", name)
			doc.pull_pending_leads()
			doc.push_availability()
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"Cloud Container Auto-Sync Failed: {name}")
