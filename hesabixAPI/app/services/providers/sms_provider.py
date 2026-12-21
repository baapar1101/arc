from __future__ import annotations

from typing import Optional, Tuple, Union
from app.core.settings import get_settings
from app.services.providers.behin_sms_provider import BehinSmsProvider
from app.services.providers.sunway_sms_provider import SunwaySmsProvider
from app.services.providers.payamresan_sms_provider import PayamResanSmsProvider
from app.utils.phone_utils import normalize_phone_number

_SMS_PANEL_PROVIDERS = frozenset({"behinsms", "behin_sms", "sunwaysms", "sunway_sms"})


class SmsProvider:
	def __init__(
		self,
		*,
		provider_name: str | None = None,
		api_key: str | None = None,
		sender: str | None = None,
		username: str | None = None,
		password: str | None = None,
		is_flash: bool = False
	) -> None:
		env = get_settings()
		self.provider_name = provider_name or env.sms_provider_name
		self.api_key = api_key or env.sms_api_key
		self.sender = sender or env.sms_sender
		self.username = username
		self.password = password
		self.is_flash = is_flash
		
		# مقداردهی Provider واقعی
		self._provider: Optional[Union[BehinSmsProvider, SunwaySmsProvider, PayamResanSmsProvider]] = None
		if self.provider_name in ("payamresan", "payam_resan") and self.api_key and self.sender:
			self._provider = PayamResanSmsProvider(self.api_key, self.sender)
		if self.provider_name in ("behinsms", "behin_sms"):
			if self.username and self.password and self.sender:
				try:
					self._provider = BehinSmsProvider(
						username=self.username,
						password=self.password,
						sender=self.sender
					)
				except Exception as e:
					# Log error but don't fail initialization
					import structlog
					logger = structlog.get_logger()
					logger.error("failed_to_init_behinsms", error=str(e))
		elif self.provider_name in ("sunwaysms", "sunway_sms"):
			if self.username and self.password and self.sender:
				try:
					self._provider = SunwaySmsProvider(
						username=self.username,
						password=self.password,
						sender=self.sender
					)
				except Exception as e:
					import structlog
					logger = structlog.get_logger()
					logger.error("failed_to_init_sunwaysms", error=str(e))

	def is_configured(self) -> bool:
		if self.provider_name in _SMS_PANEL_PROVIDERS:
			return bool(self.username and self.password and self.sender)
		return bool(self.provider_name and self.api_key and self.sender)

	def send_text(self, *, to_phone: str, text: str) -> bool:
		"""
		ارسال پیامک (متد قدیمی برای سازگاری با کد موجود)
		
		Args:
			to_phone: شماره گیرنده
			text: متن پیامک
		
		Returns:
			True اگر ارسال موفق باشد
		"""
		success, _ = self.send_text_with_error(to_phone=to_phone, text=text)
		return success
	
	def send_text_with_error(self, *, to_phone: str, text: str) -> Tuple[bool, Optional[str]]:
		"""
		ارسال پیامک با برگرداندن پیام خطا
		
		Args:
			to_phone: شماره گیرنده
			text: متن پیامک
		
		Returns:
			(success: bool, error_message: Optional[str])
		"""
		success, _, error_msg = self.send_text_with_details(to_phone=to_phone, text=text)
		return success, error_msg
	
	def send_text_with_details(self, *, to_phone: str, text: str) -> Tuple[bool, Optional[str], Optional[str]]:
		"""
		ارسال پیامک با برگرداندن جزئیات کامل (message_id و error)
		
		Args:
			to_phone: شماره گیرنده
			text: متن پیامک
		
		Returns:
			(success: bool, message_id: Optional[str], error_message: Optional[str])
		"""
		if not self.is_configured():
			return False, None, "SMS Provider پیکربندی نشده است"
		
		# نرمال‌سازی شماره موبایل
		try:
			normalized_phone = normalize_phone_number(to_phone)
		except ValueError as e:
			return False, None, f"فرمت شماره موبایل نامعتبر: {str(e)}"
		
		# سقف نرخ به‌ازای شماره مقصد (دیتابیس — مستقل از IP و Redis)
		from app.services.sms_destination_rate_limit import (
			check_destination_sms_rate,
			record_destination_sms_send,
		)
		dest_err = check_destination_sms_rate(normalized_phone)
		if dest_err:
			import structlog
			structlog.get_logger().error("sms_send_failed", error=dest_err, phone=normalized_phone)
			return False, None, dest_err
		
		# بررسی متن پیامک
		if not text or not text.strip():
			return False, None, "متن پیامک خالی است"
		
		# استفاده از provider پیکربندی‌شده
		if self._provider:
			try:
				success, message_id, error_msg = self._provider.send_text(
					to_phone=normalized_phone,
					text=text,
					is_flash=self.is_flash
				)
				if success:
					record_destination_sms_send(normalized_phone)
				elif error_msg:
					import structlog
					logger = structlog.get_logger()
					logger.error("sms_send_failed", error=error_msg, phone=normalized_phone)
				return success, message_id, error_msg
			except Exception as e:
				import structlog
				logger = structlog.get_logger()
				logger.error("sms_send_exception", error=str(e), phone=normalized_phone, exc_info=True)
				return False, None, f"خطای غیرمنتظره در ارسال SMS: {str(e)}"
		
		# Fallback: اگر provider دیگری بود (برای آینده)
		return False, None, "Provider پشتیبانی نمی‌شود"
	
	def get_credit(self) -> tuple[bool, Optional[float], Optional[str]]:
		"""
		دریافت اعتبار باقیمانده
		
		Returns:
			(success, credit_amount, error_message)
		"""
		if not self.is_configured():
			return False, None, "SMS Provider پیکربندی نشده است"
		
		if self._provider:
			return self._provider.get_credit()
		
		return False, None, "Provider پشتیبانی نمی‌شود"


