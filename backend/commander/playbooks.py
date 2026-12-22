"""
Multilingual Emergency Playbook Templates (Owner: Prem - Member B, 25% Backend)
Task B08: Implement accurate EN / HI / TA responder checklists, PA announcements, and SMS drafts
mapped to every `HazardType` in `backend/core/schemas.py`.
"""
from backend.core.schemas import HazardType, PlaybookLanguage, PlaybookRequest, PlaybookResponse, LLMProviderUsed


def get_offline_playbook(req: PlaybookRequest) -> PlaybookResponse:
    """Placeholder contract stub for Prem (implement full EN/HI/TA templates in Task B08)."""
    return PlaybookResponse(
        hazard_type=req.hazard_type,
        severity=req.severity,
        language=req.language,
        provider_used=LLMProviderUsed.LOCAL_OFFLINE,
        situation_summary=f"{req.severity.value} {req.hazard_type.value} alert at {req.location_label} (CPI {req.cpi_score:.1f}).",
        immediate_actions=[
            "Dispatch nearest security supervisor to verify situation visually.",
            "Keep primary exit routes clear and prepare crowd redirection.",
        ],
        pa_announcement="Attention: Please follow staff instructions calmly and keep exits clear.",
        sms_dispatch=f"[{req.severity.value}] {req.hazard_type.value} at {req.location_label} ({req.camera_id}).",
    )
