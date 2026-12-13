from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import json
import re
import time
import logging

from sqlalchemy.orm import Session
from sqlalchemy import and_
from jinja2.sandbox import SandboxedEnvironment
from jinja2 import StrictUndefined, BaseLoader, TemplateSyntaxError, UndefinedError
from jinja2.runtime import Undefined

from adapters.db.models.report_template import DOCUMENT_STUDIO_ENGINE, ReportTemplate
from adapters.db.models.report_template_status_event import ReportTemplateStatusEvent
from app.core.responses import ApiError
from app.services.template_builder_compiler import compile_design_to_jinja_html
from app.services.template_design_v3_compiler import compile_template_design_to_jinja_html
from app.services.report_template_scope_registry import get_scope_meta, is_known_scope
from app.services.report_template_v2_service import validate_v2_design
from app.services.report_template_v3_service import is_v3_design, validate_v3_design
from app.services.report_template_v4_service import is_v4_design, validate_v4_design

logger = logging.getLogger(__name__)

_MODULE_SUBTYPE_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_MAX_HTML_LEN = 1_000_000
_MAX_FRAGMENT_LEN = 500_000
_MAX_NAME_LEN = 160
_MAX_DESC_LEN = 512
_MAX_MODULE_LEN = 64
_MAX_ASSETS_JSON_LEN = 2_000_000
_ALLOWED_ENGINES = frozenset({"jinja2", "builder", "template_v2"})
_ALLOWED_STATUS = frozenset({"draft", "in_review", "approved", "published", "deprecated"})
_ALLOWED_ORIENTATION = frozenset({"portrait", "landscape"})
_MAX_PAPER_LEN = 32


class ReportTemplateService:
	_ALLOWED_TRANSITIONS = {
		"draft": frozenset({"in_review", "deprecated"}),
		"in_review": frozenset({"draft", "approved", "deprecated"}),
		"approved": frozenset({"draft", "published", "deprecated"}),
		"published": frozenset({"draft", "deprecated"}),
		"deprecated": frozenset({"draft"}),
	}

	"""سرویس مدیریت قالب‌های گزارش"""
	
	# سیستم کش برای قالب‌ها — کلید (template_id, business_id)
	_template_cache: Dict[Tuple[int, Optional[int]], Tuple[ReportTemplate, float]] = {}
	CACHE_TTL = 300  # 5 دقیقه

	@staticmethod
	def list_templates(
		db: Session,
		business_id: int,
		module_key: Optional[str] = None,
		subtype: Optional[str] = None,
		status: Optional[str] = None,
		only_published: bool = False,
	) -> List[ReportTemplate]:
		q = db.query(ReportTemplate).filter(
			ReportTemplate.business_id == int(business_id),
			ReportTemplate.engine != DOCUMENT_STUDIO_ENGINE,
		)
		if module_key:
			q = q.filter(ReportTemplate.module_key == str(module_key))
		if subtype:
			q = q.filter(ReportTemplate.subtype == str(subtype))
		if status:
			q = q.filter(ReportTemplate.status == str(status))
		if only_published:
			q = q.filter(ReportTemplate.status == "published")
		q = q.order_by(ReportTemplate.updated_at.desc())
		return q.all()

	@staticmethod
	def latest_status_event(
		db: Session,
		template_id: int,
		business_id: int,
	) -> Optional[ReportTemplateStatusEvent]:
		return (
			db.query(ReportTemplateStatusEvent)
			.filter(
				ReportTemplateStatusEvent.report_template_id == int(template_id),
				ReportTemplateStatusEvent.business_id == int(business_id),
			)
			.order_by(ReportTemplateStatusEvent.created_at.desc())
			.first()
		)

	@staticmethod
	def list_status_events(
		db: Session,
		template_id: int,
		business_id: int,
		limit: int = 50,
	) -> List[ReportTemplateStatusEvent]:
		lim = max(1, min(int(limit or 50), 200))
		return (
			db.query(ReportTemplateStatusEvent)
			.filter(
				ReportTemplateStatusEvent.report_template_id == int(template_id),
				ReportTemplateStatusEvent.business_id == int(business_id),
			)
			.order_by(ReportTemplateStatusEvent.created_at.desc())
			.limit(lim)
			.all()
		)

	@staticmethod
	def get_template(db: Session, template_id: int, business_id: Optional[int] = None) -> Optional[ReportTemplate]:
		try:
			q = db.query(ReportTemplate).filter(
				ReportTemplate.id == int(template_id),
				ReportTemplate.engine != DOCUMENT_STUDIO_ENGINE,
			)
			if business_id is not None:
				q = q.filter(ReportTemplate.business_id == int(business_id))
			return q.first()
		except Exception as e:
			logger.error(f"Error getting template {template_id}: {e}", exc_info=True)
			return None
	
	@staticmethod
	def get_template_cached(
		db: Session, 
		template_id: int, 
		business_id: Optional[int] = None
	) -> Optional[ReportTemplate]:
		"""دریافت قالب با کش"""
		cache_key = (int(template_id), int(business_id) if business_id is not None else None)
		if cache_key in ReportTemplateService._template_cache:
			template, cached_time = ReportTemplateService._template_cache[cache_key]
			if time.time() - cached_time < ReportTemplateService.CACHE_TTL:
				return template
		
		template = ReportTemplateService.get_template(db, template_id, business_id)
		if template:
			ReportTemplateService._template_cache[cache_key] = (template, time.time())
		return template
	
	@staticmethod
	def invalidate_cache(template_id: int, business_id: Optional[int] = None):
		"""پاک کردن کش یک قالب (با business_id برای کلید ترکیبی)"""
		if business_id is not None:
			ReportTemplateService._template_cache.pop((int(template_id), int(business_id)), None)
		else:
			# حذف هر ورودی با این template_id (سازگاری با کش قدیمی)
			keys_to_del = [k for k in ReportTemplateService._template_cache if k[0] == int(template_id)]
			for k in keys_to_del:
				ReportTemplateService._template_cache.pop(k, None)

	@staticmethod
	def _validate_known_scope(module_key: str, subtype: Optional[str]) -> None:
		if not is_known_scope(module_key, subtype):
			st = subtype or "none"
			raise ApiError(
				"VALIDATION_ERROR",
				f"Unknown template scope: {module_key}/{st}",
				http_status=400,
			)

	@staticmethod
	def validate_builder_design_scope(
		module_key: str,
		subtype: Optional[str],
		design: Dict[str, Any],
	) -> Dict[str, List[str]]:
		errors: List[str] = []
		warnings: List[str] = []
		meta = get_scope_meta(module_key, subtype)
		if not meta:
			errors.append("Unknown template scope")
			return {"errors": errors, "warnings": warnings}
		allowed = set(meta.allowed_blocks or set())
		all_blocks: List[Dict[str, Any]] = []
		for section in ("header", "blocks", "footer"):
			for b in (design.get(section) or []):
				if isinstance(b, dict):
					all_blocks.append(b)
		if not all_blocks:
			errors.append("Builder design is empty")
			return {"errors": errors, "warnings": warnings}
		for b in all_blocks:
			bt = str((b.get("type") or "")).strip().lower()
			if not bt:
				errors.append("Block type is missing")
				continue
			if allowed and bt not in allowed:
				errors.append(f"Block '{bt}' is not allowed for this scope")
			props = (b.get("props") or {}) if isinstance(b.get("props"), dict) else {}
			show_if = str(props.get("showIf") or "").strip()
			if show_if:
				try:
					SandboxedEnvironment(loader=BaseLoader(), autoescape=True).from_string(
						f"{{% if {show_if} %}}ok{{% endif %}}"
					)
				except TemplateSyntaxError as ex:
					errors.append(f"Invalid showIf expression in block '{bt}': {ex.message}")
			if bt == "totals":
				for idx, item in enumerate((props.get("items") or []), start=1):
					expr = str((item or {}).get("expr") or "").strip()
					if not expr:
						errors.append(f"Missing totals expression in row {idx}")
						continue
					try:
						SandboxedEnvironment(loader=BaseLoader(), autoescape=True).from_string(
							f"{{{{ {expr} }}}}"
						)
					except TemplateSyntaxError as ex:
						errors.append(f"Invalid totals expression in row {idx}: {ex.message}")
		if module_key == "invoices" and (subtype or "") in ("detail", "receipt"):
			found_types = {str((b.get("type") or "")).strip().lower() for b in all_blocks}
			if "table" not in found_types:
				warnings.append("Invoice template usually needs an items table block")
			if "totals" not in found_types:
				warnings.append("Invoice template usually needs a totals block")
		return {"errors": errors, "warnings": warnings}

	@staticmethod
	def validate_template_v2_design_scope(
		module_key: str,
		subtype: Optional[str],
		design: Dict[str, Any],
	) -> Dict[str, List[str]]:
		if is_v4_design(design):
			return validate_v4_design(module_key, subtype, design)
		if is_v3_design(design):
			return validate_v3_design(module_key, subtype, design)
		return validate_v2_design(module_key, subtype, design)

	@staticmethod
	def _validate_v4_assets_before_write(
		module_key: str,
		subtype: Optional[str],
		assets: Any,
	) -> None:
		if not isinstance(assets, dict):
			return
		design = assets.get("template_design") or assets.get("design")
		if not isinstance(design, dict) or not is_v4_design(design):
			return
		validation = validate_v4_design(module_key, subtype, design)
		if validation.get("errors"):
			raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR" + "; ".join(validation["errors"]),
				http_status=400,
				details={
					"errors": validation["errors"],
					"warnings": validation.get("warnings") or [],
				},
			)

	@staticmethod
	def validate_template_payload(data: Dict[str, Any], *, is_update: bool) -> None:
		"""اعتبارسنجی ورودی ایجاد/ویرایش قالب (واردات JSON و فرم)."""
		present = set(data.keys())

		def _str_field(key: str, max_len: int, *, required_on_create: bool) -> None:
			if is_update and key not in present:
				return
			val = data.get(key)
			if not is_update and required_on_create:
				if val is None or (isinstance(val, str) and not val.strip()):
					raise ApiError("VALIDATION_ERROR", f"Missing or empty field: {key}", http_status=400)
			if key in present and val is not None:
				if not isinstance(val, str):
					raise ApiError("VALIDATION_ERROR", f"{key} must be a string", http_status=400)
				if len(val) > max_len:
					raise ApiError("VALIDATION_ERROR", f"{key} is too long (max {max_len})", http_status=400)

		def _module_or_subtype(key: str) -> None:
			if is_update and key not in present:
				return
			val = data.get(key)
			if not is_update and key == "module_key":
				if val is None or not str(val).strip():
					raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)
			if key in present and val is not None:
				s = str(val).strip()
				if not s:
					if key == "subtype":
						return
					raise ApiError("VALIDATION_ERROR", f"Invalid {key}", http_status=400)
				if len(s) > _MAX_MODULE_LEN or not _MODULE_SUBTYPE_KEY_RE.match(s):
					raise ApiError(
						"VALIDATION_ERROR",
						f"Invalid {key}: use lowercase letters, digits and underscore (max {_MAX_MODULE_LEN})",
						http_status=400,
					)

		_module_or_subtype("module_key")
		_module_or_subtype("subtype")

		_str_field("name", _MAX_NAME_LEN, required_on_create=True)
		_str_field("description", _MAX_DESC_LEN, required_on_create=False)

		if not is_update or "content_html" in present:
			ch = data.get("content_html")
			if not is_update:
				if ch is None or not isinstance(ch, str) or not ch.strip():
					raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)
			if ch is not None:
				if not isinstance(ch, str):
					raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)
				if len(ch) > _MAX_HTML_LEN:
					raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=413)

		for frag in ("content_css", "header_html", "footer_html"):
			if frag in present and data.get(frag) is not None:
				v = data[frag]
				if not isinstance(v, str):
					raise ApiError("VALIDATION_ERROR", f"{frag} must be a string", http_status=400)
				if len(v) > _MAX_FRAGMENT_LEN:
					raise ApiError("VALIDATION_ERROR", f"{frag} is too large", http_status=413)

		if "engine" in present and data.get("engine") is not None:
			eng = str(data["engine"]).lower()
			if eng not in _ALLOWED_ENGINES:
				raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)

		if "status" in present and data.get("status") is not None:
			st = str(data["status"]).lower()
			if st not in _ALLOWED_STATUS:
				raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)

		if "paper_size" in present and data.get("paper_size") not in (None, ""):
			ps = str(data["paper_size"]).strip()
			if len(ps) > _MAX_PAPER_LEN:
				raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)

		if "orientation" in present and data.get("orientation") not in (None, ""):
			ori = str(data["orientation"]).lower()
			if ori not in _ALLOWED_ORIENTATION:
				raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)

		if "margins" in present and data.get("margins") is not None:
			mg = data["margins"]
			if not isinstance(mg, dict):
				raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)
			for k, v in mg.items():
				if k not in ("top", "right", "bottom", "left"):
					raise ApiError("VALIDATION_ERROR", f"Invalid margin key: {k}", http_status=400)
				if v is not None and not isinstance(v, (int, float)):
					try:
						float(v)
					except (TypeError, ValueError):
						raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)

		if "assets" in present and data.get("assets") is not None:
			ass = data["assets"]
			if not isinstance(ass, dict):
				raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)
			try:
				encoded = json.dumps(ass, ensure_ascii=False)
			except (TypeError, ValueError) as e:
				raise ApiError("VALIDATION_ERROR", f"assets is not JSON-serializable: {e}", http_status=400)
			if len(encoded) > _MAX_ASSETS_JSON_LEN:
				raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=413)

		if "version" in present and data.get("version") is not None:
			try:
				vn = int(data["version"])
				if vn < 1:
					raise ValueError
			except (TypeError, ValueError):
				raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)

	@staticmethod
	def create_template(db: Session, data: Dict[str, Any], user_id: int) -> ReportTemplate:
		data = dict(data or {})
		ReportTemplateService.validate_template_payload(data, is_update=False)
		ReportTemplateService._validate_known_scope(
			str(data.get("module_key") or ""),
			(data.get("subtype") or None),
		)
		ReportTemplateService._validate_v4_assets_before_write(
			str(data.get("module_key") or ""),
			(data.get("subtype") or None),
			data.get("assets"),
		)
		entity = ReportTemplate(
			business_id=int(data["business_id"]),
			module_key=str(data["module_key"]),
			subtype=(data.get("subtype") or None),
			name=str(data["name"]),
			description=(data.get("description") or None),
			engine=str(data.get("engine") or "jinja2"),
			status=str(data.get("status") or "draft"),
			is_default=bool(data.get("is_default") or False),
			version=int(data.get("version") or 1),
			content_html=str(data["content_html"]),
			content_css=(data.get("content_css") or None),
			header_html=(data.get("header_html") or None),
			footer_html=(data.get("footer_html") or None),
			paper_size=(data.get("paper_size") or None),
			orientation=(data.get("orientation") or None),
			margins=(data.get("margins") or None),
			assets=(data.get("assets") or None),
			created_by=int(user_id),
		)
		db.add(entity)
		db.commit()
		db.refresh(entity)
		return entity

	@staticmethod
	def update_template(db: Session, template_id: int, data: Dict[str, Any], business_id: int) -> ReportTemplate:
		entity = ReportTemplateService.get_template(db, template_id, business_id)
		if not entity:
			raise ApiError("NOT_FOUND", "NOT_FOUND", http_status=404)
		data = dict(data or {})
		if data:
			ReportTemplateService.validate_template_payload(data, is_update=True)
		next_module_key = str(data.get("module_key") if "module_key" in data else entity.module_key)
		next_subtype = (data.get("subtype") if "subtype" in data else entity.subtype) or None
		ReportTemplateService._validate_known_scope(next_module_key, next_subtype)
		if "assets" in data or "module_key" in data or "subtype" in data:
			ReportTemplateService._validate_v4_assets_before_write(
				next_module_key,
				next_subtype,
				data.get("assets") if "assets" in data else entity.assets,
			)
		for field in [
			"module_key", "subtype", "name", "description", "engine", "status",
			"content_html", "content_css", "header_html", "footer_html",
			"paper_size", "orientation", "margins", "assets"
		]:
			if field in data:
				setattr(entity, field, data.get(field))
		# bump version on content / builder / engine changes
		if any(
			k in data
			for k in (
				"content_html",
				"content_css",
				"header_html",
				"footer_html",
				"assets",
				"engine",
			)
		):
			entity.version = int((entity.version or 1) + 1)
		db.commit()
		db.refresh(entity)
		# پاک کردن کش
		ReportTemplateService.invalidate_cache(template_id, business_id)
		return entity

	@staticmethod
	def delete_template(db: Session, template_id: int, business_id: int) -> None:
		entity = ReportTemplateService.get_template(db, template_id, business_id)
		if not entity:
			return
		db.delete(entity)
		db.commit()
		# پاک کردن کش
		ReportTemplateService.invalidate_cache(template_id, business_id)

	@staticmethod
	def publish_template(db: Session, template_id: int, business_id: int, is_published: bool = True) -> ReportTemplate:
		entity = ReportTemplateService.get_template(db, template_id, business_id)
		if not entity:
			raise ApiError("NOT_FOUND", "NOT_FOUND", http_status=404)
		target = "published" if is_published else "draft"
		return ReportTemplateService.transition_status(
			db=db,
			template_id=template_id,
			business_id=business_id,
			to_status=target,
			reason=None,
			actor_user_id=None,
		)

	@staticmethod
	def transition_status(
		db: Session,
		template_id: int,
		business_id: int,
		to_status: str,
		reason: Optional[str] = None,
		actor_user_id: Optional[int] = None,
	) -> ReportTemplate:
		entity = ReportTemplateService.get_template(db, template_id, business_id)
		if not entity:
			raise ApiError("NOT_FOUND", "NOT_FOUND", http_status=404)
		dst = str(to_status or "").strip().lower()
		if dst not in _ALLOWED_STATUS:
			raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)
		src = str(entity.status or "draft").strip().lower()
		if src == dst:
			return entity
		allowed = ReportTemplateService._ALLOWED_TRANSITIONS.get(src, frozenset())
		if dst not in allowed:
			raise ApiError(
				"VALIDATION_ERROR",
				f"Invalid status transition: {src} -> {dst}",
				http_status=400,
			)
		entity.status = dst
		db.add(
			ReportTemplateStatusEvent(
				report_template_id=int(entity.id),
				business_id=int(business_id),
				from_status=src,
				to_status=dst,
				reason=(reason or None),
				actor_user_id=(int(actor_user_id) if actor_user_id is not None else None),
			)
		)
		db.commit()
		db.refresh(entity)
		return entity

	@staticmethod
	def set_default(db: Session, business_id: int, module_key: str, subtype: Optional[str], template_id: int) -> ReportTemplate:
		entity = ReportTemplateService.get_template(db, template_id, business_id)
		if not entity or entity.module_key != module_key or (entity.subtype or None) != (subtype or None):
			raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)
		# unset other defaults in scope
		try:
			db.query(ReportTemplate).filter(
				and_(
					ReportTemplate.business_id == int(business_id),
					ReportTemplate.module_key == str(module_key),
					ReportTemplate.subtype.is_(subtype if subtype is not None else None),
					ReportTemplate.is_default.is_(True),
				)
			).update({ReportTemplate.is_default: False})
		except Exception:
			pass
		entity.is_default = True
		db.commit()
		db.refresh(entity)
		return entity

	@staticmethod
	def resolve_default(db: Session, business_id: int, module_key: str, subtype: Optional[str]) -> Optional[ReportTemplate]:
		try:
			q = db.query(ReportTemplate).filter(
				and_(
					ReportTemplate.business_id == int(business_id),
					ReportTemplate.module_key == str(module_key),
					ReportTemplate.status == "published",
					ReportTemplate.engine != DOCUMENT_STUDIO_ENGINE,
					ReportTemplate.is_default.is_(True),
				)
			)
			if subtype is not None:
				q = q.filter(ReportTemplate.subtype == str(subtype))
			else:
				q = q.filter(ReportTemplate.subtype.is_(None))
			return q.first()
		except Exception:
			return None

	@staticmethod
	def render_with_template(
		template: ReportTemplate,
		context: Dict[str, Any],
		*,
		page_paper_size: Optional[str] = None,
		page_orientation: Optional[str] = None,
	) -> str:
		engine_name = str(getattr(template, "engine", "") or "").lower()
		# اگر engine=builder/template_v2 باشد، از design داخل assets خروجی HTML/CSS/Header/Footer تولید می‌کنیم
		if engine_name in ("builder", "template_v2"):
			try:
				assets = getattr(template, "assets", None) or {}
				if engine_name == "template_v2":
					design = assets.get("template_design") or assets.get("design") or {}
					html, css, header_html, footer_html = compile_template_design_to_jinja_html(design)
				else:
					design = assets.get("builder_design") or assets.get("design") or {}
					html, css, header_html, footer_html = compile_design_to_jinja_html(design)
				class _Temp:
					pass
				tmp = _Temp()
				tmp.content_html = html
				tmp.content_css = css or getattr(template, "content_css", None)
				tmp.header_html = header_html or getattr(template, "header_html", None)
				tmp.footer_html = footer_html or getattr(template, "footer_html", None)
				tmp.paper_size = getattr(template, "paper_size", None)
				tmp.orientation = getattr(template, "orientation", None)
				tmp.margins = getattr(template, "margins", None)
				template = tmp  # type: ignore[assignment]
			except Exception as ex:
				logger.error("Template compile error (engine=%s): %s", engine_name, ex)
				raise ApiError("TEMPLATE_COMPILE_ERROR", "TEMPLATE_COMPILE_ERROR",
					http_status=400,
				) from ex
		"""رندر امن Jinja2"""
		if not template or not template.content_html:
			raise ApiError("INVALID_TEMPLATE", "Template HTML is empty", http_status=400)
		env = SandboxedEnvironment(
			loader=BaseLoader(),
			autoescape=True,
			undefined=StrictUndefined,
			enable_async=False,
		)
		# فیلترهای ساده کاربردی
		def _default_filter(v, d="", boolean=False):
			if isinstance(v, Undefined):
				return d
			if boolean:
				return v if v else d
			return v if v not in (None, "") else d

		env.filters["default"] = _default_filter
		env.filters["upper"] = lambda v: str(v).upper()
		env.filters["lower"] = lambda v: str(v).lower()
		def _smart_number(v, max_decimals: int = 2):
			"""عدد با جداکننده هزارگان و حذف .0 های اضافی؛ None => رشته خالی"""
			if v is None:
				return ""
			try:
				n = float(v)
				if abs(n - round(n)) < 1e-9:
					return f"{int(round(n)):,}"
				s = f"{n:,.{int(max_decimals)}f}"
				if "." in s:
					s = s.rstrip("0").rstrip(".")
				return s
			except Exception:
				return "" if v is None else str(v)
		env.filters["smart_number"] = _smart_number
		def _ltr(v):
			"""Wrap text in a span forcing LTR direction (useful for numbers in RTL PDFs)."""
			s = "" if v is None else str(v)
			return f'<span style="direction:ltr; unicode-bidi:plaintext; font-variant-numeric: tabular-nums">{s}</span>'
		env.filters["ltr"] = _ltr
		def _money(v, decimals: int = 0, sep: str = ","):
			if isinstance(v, Undefined) or v is None or v == "":
				return ""
			try:
				n = float(v)
			except Exception:
				return str(v)
			if decimals <= 0:
				s = f"{int(round(n)):,}"
			else:
				s = f"{n:,.{decimals}f}"
			return s.replace(",", sep)
		env.filters["money"] = _money
		def _date(v, fmt: str = "%Y/%m/%d"):
			try:
				import datetime
				if isinstance(v, (int, float)):
					dt = datetime.datetime.fromtimestamp(v)
				elif isinstance(v, str):
					# تلاش ساده: ISO یا yyyy-mm-dd
					try:
						dt = datetime.datetime.fromisoformat(v.replace("Z", "+00:00"))
					except Exception:
						try:
							parts = v.split("-")
							dt = datetime.datetime(int(parts[0]), int(parts[1]), int(parts[2][:2]))
						except Exception:
							return v
				elif hasattr(v, "strftime"):
					dt = v  # type: ignore[assignment]
				else:
					return str(v)
				return dt.strftime(fmt)
			except Exception:
				return str(v)
		env.filters["date"] = _date
		
		# فیلتر اعداد فارسی
		def _persian_number(v):
			"""تبدیل اعداد انگلیسی به فارسی"""
			persian_digits = '۰۱۲۳۴۵۶۷۸۹'
			english_digits = '0123456789'
			s = str(v)
			for en, fa in zip(english_digits, persian_digits):
				s = s.replace(en, fa)
			return s
		env.filters["persian"] = _persian_number
		
		# فیلتر فرمت شماره حساب
		def _account_number(v, format_type="standard"):
			"""فرمت شماره حساب: 1234-567-890"""
			s = str(v).replace("-", "").replace(" ", "")
			if format_type == "standard" and len(s) >= 9:
				return f"{s[:4]}-{s[4:7]}-{s[7:]}"
			return s
		env.filters["account"] = _account_number
		
		# فیلتر خلاصه متن
		def _truncate(v, length=50, suffix="..."):
			"""کوتاه کردن متن"""
			s = str(v)
			if len(s) <= length:
				return s
			return s[:length] + suffix
		env.filters["truncate"] = _truncate
		
		# فیلتر شرطی برای نمایش/مخفی کردن
		def _show_if(condition, true_val, false_val=""):
			"""نمایش شرطی"""
			return true_val if condition else false_val
		env.filters["show_if"] = _show_if

		# تزریق assets به context برای دسترسی در قالب‌ها (مثلاً assets.images['logo'])
		try:
			ctx = dict(context or {})
			if hasattr(template, "assets") and getattr(template, "assets"):
				ctx.setdefault("assets", getattr(template, "assets"))
		except Exception:
			ctx = dict(context or {})
		for _key in (
			"business_logo_data_uri",
			"business_name",
			"invoice_footer_note",
			"invoice_verify_qr_data_uri",
			"invoice_date_jalali",
			"document_date_jalali",
			"document_date_display",
			"document_date",
			"code",
			"created_by_name",
			"issuer_name",
			"generated_at",
			"description",
			"title_text",
			"date_now",
		):
			ctx.setdefault(_key, "")
		def _render_jinja_fragment(source: str, *, fragment: str) -> str:
			src = (source or "").strip()
			if not src:
				return ""
			try:
				return env.from_string(src).render(**ctx)
			except TemplateSyntaxError as e:
				logger.error(
					"Template syntax error in %s for template %s: %s",
					fragment,
					getattr(template, "id", "unknown"),
					e,
					exc_info=True,
				)
				raise ApiError("TEMPLATE_SYNTAX_ERROR", "TEMPLATE_SYNTAX_ERROR",
					http_status=400,
				) from e
			except UndefinedError as e:
				logger.warning(
					"Undefined variable in %s for template %s: %s",
					fragment,
					getattr(template, "id", "unknown"),
					e,
					exc_info=True,
				)
				raise ApiError("TEMPLATE_VARIABLE_ERROR", "TEMPLATE_VARIABLE_ERROR",
					http_status=400,
				) from e
			except Exception as e:
				logger.exception(
					"Template rendering error in %s for template %s: %s",
					fragment,
					getattr(template, "id", "unknown"),
					e,
				)
				raise ApiError("TEMPLATE_RENDER_ERROR", "TEMPLATE_RENDER_ERROR",
					http_status=500,
				) from e

		try:
			html = _render_jinja_fragment(template.content_html, fragment="بدنه قالب")
		except ApiError:
			raise

		# تنظیمات صفحه (@page) از روی ویژگی‌های قالب (با امکان override از چاپ/PDF)
		try:
			from app.services.pdf.page_size import (
				build_page_size_css,
				default_receipt_margins,
				is_receipt_paper,
				receipt_page_chrome_css,
			)

			page_css_parts = []
			ps_eff = (page_paper_size or "").strip() or (getattr(template, "paper_size", None) or "").strip()
			ori_eff = (page_orientation or "").strip().lower() or (getattr(template, "orientation", None) or "").strip().lower()
			if is_receipt_paper(ps_eff) and ori_eff not in ("portrait", "landscape"):
				ori_eff = "portrait"
			if ps_eff:
				page_css_parts.append(f"size: {build_page_size_css(ps_eff, ori_eff or 'portrait')};")
			elif ori_eff in ("portrait", "landscape"):
				page_css_parts.append(f"size: A4 {ori_eff};")
			margins = template.margins or {}
			if is_receipt_paper(ps_eff) and not margins:
				margins = default_receipt_margins()
			mt = margins.get("top")
			mr = margins.get("right")
			mb = margins.get("bottom")
			ml = margins.get("left")
			def _mm(v):
				try:
					if v is None:
						return None
					# اگر رشته باشد، به mm ختم شود
					s = str(v).strip()
					return s if s.endswith("mm") else f"{s}mm"
				except Exception:
					return None
			mt, mr, mb, ml = _mm(mt), _mm(mr), _mm(mb), _mm(ml)
			# اگر هر چهار مقدار موجود بود از shorthand استفاده کن؛ در غیر این صورت هرکدام جداگانه
			if all(x is not None for x in (mt, mr, mb, ml)):
				page_css_parts.append(f"margin: {mt} {mr} {mb} {ml};")
			else:
				if mt is not None:
					page_css_parts.append(f"margin-top: {mt};")
				if mr is not None:
					page_css_parts.append(f"margin-right: {mr};")
				if mb is not None:
					page_css_parts.append(f"margin-bottom: {mb};")
				if ml is not None:
					page_css_parts.append(f"margin-left: {ml};")
			# اگر چیزی برای @page داریم، تزریق کنیم
			if page_css_parts:
				page_css = "@page { " + " ".join(page_css_parts) + " }"
				if is_receipt_paper(ps_eff):
					from app.core.i18n import DEFAULT_LOCALE, get_translator

					tr = context.get("tr")
					if tr is None:
						loc = context.get("locale") or (
							"fa" if context.get("is_fa") else DEFAULT_LOCALE
						)
						tr = get_translator(str(loc))
					cont = tr.t("UI_INVOICE_CONTINUED", default="Continued")
					page_css = page_css + receipt_page_chrome_css(continuation_label=cont)
				if "</head>" in html:
					html = html.replace("</head>", f"<style>{page_css}</style></head>")
				else:
					html = f"<head><style>{page_css}</style></head>{html}"
		except Exception:
			# اگر مشکلی بود، رندر را متوقف نکنیم
			pass

		# درج CSS سفارشی در <style>
		css = _render_jinja_fragment(
			getattr(template, "content_css", None) or "",
			fragment="CSS قالب",
		)
		if css:
			# ساده: تزریق داخل head اگر وجود دارد
			if "</head>" in html:
				html = html.replace("</head>", f"<style>{css}</style></head>")
			else:
				html = f"<head><style>{css}</style></head>{html}"
		# درج Header/Footer ساده در بدنه (در صورت وجود). طراح می‌تواند با CSS آن‌ها را به fixed تبدیل کند.
		try:
			header_html = _render_jinja_fragment(
				getattr(template, "header_html", None) or "",
				fragment="سربرگ قالب",
			)
			footer_html = _render_jinja_fragment(
				getattr(template, "footer_html", None) or "",
				fragment="پاورقی قالب",
			)
			if header_html:
				insertion = f'<div class="__tpl-header">{header_html}</div>'
				if "<body" in html and "</body>" in html:
					html = html.replace("<body", "<body", 1)  # no-op anchor
					body_start = html.find(">") + 1 if html.startswith("<body") else html.find("<body")
					# ساده: دقیقا بعد از تگ <body> درج می‌کنیم
					html = html.replace("<body>", f"<body>{insertion}", 1)
				else:
					html = f"{insertion}{html}"
			if footer_html:
				insertion = f'<div class="__tpl-footer">{footer_html}</div>'
				if "</body>" in html:
					html = html.replace("</body>", f"{insertion}</body>", 1)
				else:
					html = f"{html}{insertion}"
		except ApiError:
			raise
		return html

	@staticmethod
	def try_render_resolved(
		db: Session,
		business_id: int,
		module_key: str,
		subtype: Optional[str],
		context: Dict[str, Any],
		explicit_template_id: Optional[int] = None,
		*,
		page_paper_size: Optional[str] = None,
		page_orientation: Optional[str] = None,
	) -> Optional[str]:
		"""اگر قالبی مشخص/پیش‌فرض باشد، HTML رندر شده را برمی‌گرداند؛ در غیر این صورت None."""
		template: Optional[ReportTemplate] = None
		if explicit_template_id is not None:
			t = ReportTemplateService.get_template(db, int(explicit_template_id), business_id)
			# فقط قالب‌های published و هم‌خوان با module/subtype درخواستی
			if t and t.status == "published":
				st_req = subtype if subtype is not None else None
				st_tpl = t.subtype if t.subtype is not None else None
				if t.module_key == str(module_key) and st_tpl == st_req:
					template = t
		if template is None:
			template = ReportTemplateService.resolve_default(db, business_id, module_key, subtype)
		if template is None:
			return None
		try:
			return ReportTemplateService.render_with_template(
				template,
				context,
				page_paper_size=page_paper_size,
				page_orientation=page_orientation,
			)
		except ApiError:
			# خطاهای API را propagate کنیم
			raise
		except Exception as e:
			# خطای قالب نباید خروجی را کاملاً متوقف کند، اما لاگ می‌کنیم
			logger.warning(f"Template rendering failed for template {template.id if template else 'unknown'}: {e}", exc_info=True)
			return None
	
	@staticmethod
	def validate_template(content_html: str, context: Dict[str, Any] = None) -> List[str]:
		"""اعتبارسنجی قالب و برگرداندن لیست خطاها"""
		errors = []
		try:
			env = SandboxedEnvironment(loader=BaseLoader(), autoescape=True, undefined=StrictUndefined)
			template_obj = env.from_string(content_html)
			# تست رندر با context خالی یا نمونه
			test_context = context or {}
			template_obj.render(**test_context)
		except TemplateSyntaxError as e:
			errors.append(f"خطای دستور: {e.message} در خط {e.lineno}")
		except UndefinedError as e:
			errors.append(f"متغیر تعریف نشده: {e.message}")
		except Exception as e:
			errors.append(f"خطای رندر: {str(e)}")
		return errors
