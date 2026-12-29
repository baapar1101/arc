"""User-facing copy for the standalone MCP OAuth consent page."""
from __future__ import annotations

from typing import Dict

from app.core.branding import rebrand_product_text
from app.core.i18n import Translator, apply_format


def oauth_ui_strings(tr: Translator, *, client_html: str = "") -> Dict[str, str]:
    t = tr.t

    def g(key: str, default: str) -> str:
        return t(key, default=default)

    intro = apply_format(
        g(
            "MCP_OAUTH_INTRO",
            default="{client} is requesting access to Hesabix tools. Continue only if you started this request.",
        ),
        client=client_html or "{client}",
    )
    strings = {
        "MCP_OAUTH_TITLE": g("MCP_OAUTH_TITLE", "Secure connection | Hesabix"),
        "MCP_OAUTH_EYEBROW": g("MCP_OAUTH_EYEBROW", "Hesabix · Connect to AI"),
        "MCP_OAUTH_H1": g("MCP_OAUTH_H1", "Secure account connection"),
        "MCP_OAUTH_H1_SUPPORT": g("MCP_OAUTH_H1_SUPPORT", "Support desk connection"),
        "MCP_OAUTH_EYEBROW_SUPPORT": g("MCP_OAUTH_EYEBROW_SUPPORT", "Hesabix · Support MCP"),
        "MCP_OAUTH_INTRO": intro,
        "MCP_OAUTH_TRUST": g("MCP_OAUTH_TRUST", "Your sign-in happens directly in Hesabix"),
        "MCP_OAUTH_STEPS_ARIA": g("MCP_OAUTH_STEPS_ARIA", "Connection steps"),
        "MCP_OAUTH_STEP_1_NUM": g("MCP_OAUTH_STEP_1_NUM", "1"),
        "MCP_OAUTH_STEP_1": g("MCP_OAUTH_STEP_1", "Identity"),
        "MCP_OAUTH_STEP_2_NUM": g("MCP_OAUTH_STEP_2_NUM", "2"),
        "MCP_OAUTH_STEP_2": g("MCP_OAUTH_STEP_2", "Choose access"),
        "MCP_OAUTH_LOGIN_HEADING": g("MCP_OAUTH_LOGIN_HEADING", "Sign in to Hesabix"),
        "MCP_OAUTH_LOGIN_HINT": g(
            "MCP_OAUTH_LOGIN_HINT",
            "Sign in with a one-time code or your Hesabix password.",
        ),
        "MCP_OAUTH_AUTH_MODE_ARIA": g("MCP_OAUTH_AUTH_MODE_ARIA", "Sign-in method"),
        "MCP_OAUTH_MODE_OTP": g("MCP_OAUTH_MODE_OTP", "One-time code"),
        "MCP_OAUTH_MODE_PASSWORD": g("MCP_OAUTH_MODE_PASSWORD", "Password"),
        "MCP_OAUTH_CHANNEL_LABEL": g("MCP_OAUTH_CHANNEL_LABEL", "Send the code via"),
        "MCP_OAUTH_CHANNEL_ARIA": g("MCP_OAUTH_CHANNEL_ARIA", "Code delivery method"),
        "MCP_OAUTH_SMS": g("MCP_OAUTH_SMS", "SMS"),
        "MCP_OAUTH_EMAIL": g("MCP_OAUTH_EMAIL", "Email"),
        "MCP_OAUTH_MOBILE_LABEL": g("MCP_OAUTH_MOBILE_LABEL", "Mobile number"),
        "MCP_OAUTH_MOBILE_PLACEHOLDER": g("MCP_OAUTH_MOBILE_PLACEHOLDER", "e.g. 09121234567"),
        "MCP_OAUTH_EMAIL_LABEL": g("MCP_OAUTH_EMAIL_LABEL", "Email address"),
        "MCP_OAUTH_EMAIL_PLACEHOLDER": g("MCP_OAUTH_EMAIL_PLACEHOLDER", "e.g. name@example.com"),
        "MCP_OAUTH_ID_OR_MOBILE": g("MCP_OAUTH_ID_OR_MOBILE", "Email or mobile number"),
        "MCP_OAUTH_ID_OR_MOBILE_PH": g(
            "MCP_OAUTH_ID_OR_MOBILE_PH",
            "Hesabix email or mobile number",
        ),
        "MCP_OAUTH_PASSWORD_LABEL": g("MCP_OAUTH_PASSWORD_LABEL", "Password"),
        "MCP_OAUTH_PASSWORD_PH": g("MCP_OAUTH_PASSWORD_PH", "Hesabix password"),
        "MCP_OAUTH_CAPTCHA_LABEL": g("MCP_OAUTH_CAPTCHA_LABEL", "Image security code"),
        "MCP_OAUTH_CAPTCHA_PH": g("MCP_OAUTH_CAPTCHA_PH", "Enter the text from the image"),
        "MCP_OAUTH_CAPTCHA_LOADING": g("MCP_OAUTH_CAPTCHA_LOADING", "Loading image…"),
        "MCP_OAUTH_CAPTCHA_ALT": g("MCP_OAUTH_CAPTCHA_ALT", "New security code"),
        "MCP_OAUTH_CAPTCHA_RELOAD": g("MCP_OAUTH_CAPTCHA_RELOAD", "New image"),
        "MCP_OAUTH_SEND_CODE": g("MCP_OAUTH_SEND_CODE", "Send verification code"),
        "MCP_OAUTH_PASSWORD_CONTINUE": g("MCP_OAUTH_PASSWORD_CONTINUE", "Sign in and continue"),
        "MCP_OAUTH_OTP_HEADING": g("MCP_OAUTH_OTP_HEADING", "Enter the verification code"),
        "MCP_OAUTH_OTP_HINT": g(
            "MCP_OAUTH_OTP_HINT",
            "Find the one-time code in your SMS or email.",
        ),
        "MCP_OAUTH_DELIVERY_DEFAULT": g("MCP_OAUTH_DELIVERY_DEFAULT", "The code was sent to you."),
        "MCP_OAUTH_OTP_LABEL": g("MCP_OAUTH_OTP_LABEL", "One-time code"),
        "MCP_OAUTH_OTP_PLACEHOLDER": g("MCP_OAUTH_OTP_PLACEHOLDER", "------"),
        "MCP_OAUTH_OTP_NO_SPACES": g("MCP_OAUTH_OTP_NO_SPACES", "Enter the code without spaces."),
        "MCP_OAUTH_VERIFY": g("MCP_OAUTH_VERIFY", "Verify and continue"),
        "MCP_OAUTH_CHANGE_LOGIN": g(
            "MCP_OAUTH_CHANGE_LOGIN",
            "Change the number or delivery method",
        ),
        "MCP_OAUTH_CONSENT_HEADING": g(
            "MCP_OAUTH_CONSENT_HEADING",
            "Review and approve the connection",
        ),
        "MCP_OAUTH_CONSENT_HINT": g(
            "MCP_OAUTH_CONSENT_HINT",
            "Choose the business and access level. Only selected items are granted to this connection.",
        ),
        "MCP_OAUTH_SUPPORT_INTRO": apply_format(
            g(
                "MCP_OAUTH_SUPPORT_INTRO",
                default="{client} is requesting access to the Hesabix support desk. This is not bound to a customer business.",
            ),
            client=client_html or "{client}",
        ),
        "MCP_OAUTH_SUPPORT_CONSENT_HINT": g(
            "MCP_OAUTH_SUPPORT_CONSENT_HINT",
            "Choose support-desk tools for this operator. No customer business is required.",
        ),
        "MCP_OAUTH_NOT_OPERATOR": g(
            "MCP_OAUTH_NOT_OPERATOR",
            "This account is not a support operator.",
        ),
        "MCP_OAUTH_CAT_SUPPORT": g("MCP_OAUTH_CAT_SUPPORT", "Support"),
        "MCP_OAUTH_BUSINESS_LABEL": g("MCP_OAUTH_BUSINESS_LABEL", "Business"),
        "MCP_OAUTH_BUSINESS_PLACEHOLDER": g(
            "MCP_OAUTH_BUSINESS_PLACEHOLDER",
            "Select a business",
        ),
        "MCP_OAUTH_TOOLS_HEADING": g("MCP_OAUTH_TOOLS_HEADING", "Choose tools"),
        "MCP_OAUTH_TOOLS_HINT": g(
            "MCP_OAUTH_TOOLS_HINT",
            "Tools are grouped by category. Open a group to choose individual tools, or enable a whole category. If many tools are granted, ChatGPT discovers them by category and search.",
        ),
        "MCP_OAUTH_SEARCH_TOOLS": g("MCP_OAUTH_SEARCH_TOOLS", "Search tools"),
        "MCP_OAUTH_SEARCH_TOOLS_PH": g("MCP_OAUTH_SEARCH_TOOLS_PH", "Name, description, or category"),
        "MCP_OAUTH_SELECTED_COUNT": g("MCP_OAUTH_SELECTED_COUNT", "{selected} of {total} tools selected"),
        "MCP_OAUTH_NO_MATCHING_TOOLS": g("MCP_OAUTH_NO_MATCHING_TOOLS", "No tools match this search."),
        "MCP_OAUTH_SELECT_TOOLS": g("MCP_OAUTH_SELECT_TOOLS", "Select at least one tool."),
        "MCP_OAUTH_GRANT_ALL": g("MCP_OAUTH_GRANT_ALL", "Enable all allowed access"),
        "MCP_OAUTH_GRANT_NONE": g("MCP_OAUTH_GRANT_NONE", "Disable all access"),
        "MCP_OAUTH_APPROVE": g("MCP_OAUTH_APPROVE", "Approve and connect"),
        "MCP_OAUTH_DENY": g("MCP_OAUTH_DENY", "Deny request"),
        "MCP_OAUTH_FOOTNOTE": g(
            "MCP_OAUTH_FOOTNOTE",
            "You can revoke this connection later from Hesabix settings.",
        ),
        "MCP_OAUTH_OFFLINE_TITLE": g(
            "MCP_OAUTH_OFFLINE_TITLE",
            "Stay connected without signing in again",
        ),
        "MCP_OAUTH_OFFLINE_HINT": g(
            "MCP_OAUTH_OFFLINE_HINT",
            "Renew the connection within the period set in Hesabix settings",
        ),
        "MCP_OAUTH_NET_ERROR": g(
            "MCP_OAUTH_NET_ERROR",
            "Could not reach the server. Check your internet connection.",
        ),
        "MCP_OAUTH_PATH_404": g(
            "MCP_OAUTH_PATH_404",
            "API path “{path}” was not found on the server (HTTP 404). The server or Nginx config may need an update.",
        ),
        "MCP_OAUTH_BAD_RESPONSE": g(
            "MCP_OAUTH_BAD_RESPONSE",
            "The server response is not valid (HTTP {status}). Reload the page if this continues.",
        ),
        "MCP_OAUTH_PATH_404_RETRY": g(
            "MCP_OAUTH_PATH_404_RETRY",
            "API path “{path}” was not found on this server version (HTTP 404). Refresh the page; if it persists, the server must be updated.",
        ),
        "MCP_OAUTH_REQUEST_FAILED": g(
            "MCP_OAUTH_REQUEST_FAILED",
            "The request failed (HTTP {status}).",
        ),
        "ERR_INVALID_CAPTCHA": g(
            "ERR_INVALID_CAPTCHA",
            "The security code is incorrect. Get a new image and try again.",
        ),
        "ERR_INVALID_CREDENTIALS": g(
            "ERR_INVALID_CREDENTIALS",
            "Check the email or mobile number and password.",
        ),
        "ERR_INVALID_IDENTIFIER": g(
            "ERR_INVALID_IDENTIFIER",
            "Enter a valid email or mobile number.",
        ),
        "ERR_INVALID_OTP_FORMAT": g(
            "ERR_INVALID_OTP_FORMAT",
            "The verification code must be 6 digits.",
        ),
        "ERR_OTP_NOT_FOUND": g(
            "ERR_OTP_NOT_FOUND",
            "The verification code has expired. Request a new one.",
        ),
        "ERR_SESSION_NOT_FOUND": g(
            "ERR_SESSION_NOT_FOUND",
            "The sign-in session has expired. Request a new code.",
        ),
        "ERR_INVALID_OTP": g(
            "ERR_INVALID_OTP",
            "The code you entered is incorrect. Check it and try again.",
        ),
        "ERR_OTP_ATTEMPTS_EXCEEDED": g(
            "ERR_OTP_ATTEMPTS_EXCEEDED",
            "Too many attempts. Request a new sign-in code.",
        ),
        "ERR_RATE_LIMIT_EXCEEDED": g(
            "ERR_RATE_LIMIT_EXCEEDED",
            "Too many requests. Please wait a moment and try again.",
        ),
        "ERR_CHANNEL_NOT_SUPPORTED": g(
            "ERR_CHANNEL_NOT_SUPPORTED",
            "The selected delivery method is not available.",
        ),
        "ERR_USER_NOT_FOUND": g(
            "ERR_USER_NOT_FOUND",
            "No active account was found for this number or email. Check your sign-in details.",
        ),
        "ERR_AI_MCP_PLUGIN_NOT_ACTIVE": g(
            "AI_MCP_PLUGIN_NOT_ACTIVE",
            "The AI MCP server add-on is not active for this business. Activate or renew it from the plugin marketplace.",
        ),
        "ERR_AI_MCP_PLUGIN_EXPIRED": g(
            "AI_MCP_PLUGIN_EXPIRED",
            "The AI MCP server add-on subscription has expired. Renew it from the plugin marketplace.",
        ),
        "MCP_OAUTH_CAPTCHA_FAILED": g("MCP_OAUTH_CAPTCHA_FAILED", "The image could not be loaded"),
        "MCP_OAUTH_SENDING": g("MCP_OAUTH_SENDING", "Sending code…"),
        "MCP_OAUTH_ENTER_MOBILE": g("MCP_OAUTH_ENTER_MOBILE", "Enter the mobile number."),
        "MCP_OAUTH_ENTER_EMAIL": g("MCP_OAUTH_ENTER_EMAIL", "Enter the email address."),
        "MCP_OAUTH_EMAIL_FORMAT": g("MCP_OAUTH_EMAIL_FORMAT", "Check the email address format."),
        "MCP_OAUTH_ENTER_CAPTCHA": g("MCP_OAUTH_ENTER_CAPTCHA", "Enter the security image text."),
        "MCP_OAUTH_CAPTCHA_WAIT": g(
            "MCP_OAUTH_CAPTCHA_WAIT",
            "The security image is not ready yet. Try again in a moment.",
        ),
        "MCP_OAUTH_CODE_SENT_TO": g("MCP_OAUTH_CODE_SENT_TO", "Verification code sent to {dest}."),
        "MCP_OAUTH_CODE_SENT_ENTER": g(
            "MCP_OAUTH_CODE_SENT_ENTER",
            "The code was sent. Enter it now.",
        ),
        "MCP_OAUTH_VERIFYING": g("MCP_OAUTH_VERIFYING", "Checking the code…"),
        "MCP_OAUTH_SIGNING_IN": g("MCP_OAUTH_SIGNING_IN", "Signing in…"),
        "MCP_OAUTH_ENTER_IDENTIFIER": g(
            "MCP_OAUTH_ENTER_IDENTIFIER",
            "Enter the email or mobile number.",
        ),
        "MCP_OAUTH_ENTER_PASSWORD": g("MCP_OAUTH_ENTER_PASSWORD", "Enter the password."),
        "MCP_OAUTH_CONNECTING": g("MCP_OAUTH_CONNECTING", "Connecting…"),
        "MCP_OAUTH_RECORDING": g("MCP_OAUTH_RECORDING", "Saving…"),
        "MCP_OAUTH_LOGIN_OK": g(
            "MCP_OAUTH_LOGIN_OK",
            "Signed in. Review the requested access.",
        ),
        "MCP_OAUTH_PLUGIN_BLOCK": g(
            "MCP_OAUTH_PLUGIN_BLOCK",
            "The AI MCP server add-on is not active for this business or its subscription has expired.",
        ),
        "MCP_OAUTH_PLUGIN_BLOCK_TAIL": g(
            "MCP_OAUTH_PLUGIN_BLOCK_TAIL",
            " A new connection cannot be made until the add-on is activated.",
        ),
        "MCP_OAUTH_WRITE_SUFFIX": g("MCP_OAUTH_WRITE_SUFFIX", " · write"),
        "MCP_OAUTH_READ_SUFFIX": g("MCP_OAUTH_READ_SUFFIX", " · read-only"),
        "MCP_OAUTH_SELECT_BUSINESS": g(
            "MCP_OAUTH_SELECT_BUSINESS",
            "Select a business first.",
        ),
        "MCP_OAUTH_CAT_INVOICES": g("MCP_OAUTH_CAT_INVOICES", "Invoices"),
        "MCP_OAUTH_CAT_PRODUCTS": g("MCP_OAUTH_CAT_PRODUCTS", "Products"),
        "MCP_OAUTH_CAT_INVENTORY": g("MCP_OAUTH_CAT_INVENTORY", "Inventory"),
        "MCP_OAUTH_CAT_PEOPLE": g("MCP_OAUTH_CAT_PEOPLE", "People"),
        "MCP_OAUTH_CAT_FINANCIAL": g("MCP_OAUTH_CAT_FINANCIAL", "Finance"),
        "MCP_OAUTH_CAT_CRM": g("MCP_OAUTH_CAT_CRM", "CRM"),
        "MCP_OAUTH_CAT_REPORTS": g("MCP_OAUTH_CAT_REPORTS", "Reports"),
        "MCP_OAUTH_CAT_WORKFLOW": g("MCP_OAUTH_CAT_WORKFLOW", "Workflow"),
        "MCP_OAUTH_CAT_EXPORT": g("MCP_OAUTH_CAT_EXPORT", "Exports"),
        "MCP_OAUTH_CAT_INTEGRATION": g("MCP_OAUTH_CAT_INTEGRATION", "Integrations"),
        "MCP_OAUTH_CAT_OTHER": g("MCP_OAUTH_CAT_OTHER", "Other"),
    }
    html_keys = {"MCP_OAUTH_INTRO", "MCP_OAUTH_SUPPORT_INTRO"}
    return {
        key: rebrand_product_text(value, tr.locale, escape_html=key in html_keys)
        for key, value in strings.items()
    }
