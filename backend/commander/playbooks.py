"""Multilingual Emergency Playbook Templates (EN / HI / TA) for all HazardTypes."""
from __future__ import annotations

from typing import Dict, List, Tuple

from backend.core.schemas import (
    HazardType,
    LLMProviderUsed,
    PlaybookLanguage,
    PlaybookRequest,
    PlaybookResponse,
)

# (summary_tmpl, actions, pa_announcement, sms_tmpl)
_PLAYBOOKS_EN: Dict[HazardType, Tuple[str, List[str], str, str]] = {
    HazardType.FIRE: (
        "Active fire hazard detected at {loc} (severity {sev}, CPI {cpi:.1f}). Immediate evacuation and fire suppression required.",
        [
            "Trigger nearest manual fire alarm and notify emergency fire services immediately.",
            "Evacuate occupants via nearest unblocked emergency exits; do not use elevators.",
            "Cut non-essential electrical supply/gas valves to affected zone if safely accessible.",
            "Deploy trained fire-warden team with appropriate extinguishers only for incipient flames.",
        ],
        "Emergency attention: A fire hazard has been detected in {loc}. Please walk calmly to the nearest illuminated exit immediately.",
        "[{sev}] FIRE at {loc} ({cam}). Evacuate now & call fire brigade. CPI {cpi:.0f}.",
    ),
    HazardType.SMOKE: (
        "Early smoke plume detected at {loc} (severity {sev}, CPI {cpi:.1f}). Possible incipient fire or overheating equipment.",
        [
            "Dispatch security/safety officer immediately with thermal check or extinguisher to verify source.",
            "Shutdown HVAC intake fans drawing smoke into occupied corridors.",
            "Clear primary egress routes and keep occupants away from smoke plume.",
            "Escalate to full fire evacuation protocol if smoke thickens or flame appears.",
        ],
        "Attention visitors: Please move away from {loc} while safety teams inspect reported smoke. Follow staff directions.",
        "[{sev}] SMOKE detected at {loc} ({cam}). Verify source & prepare egress. CPI {cpi:.0f}.",
    ),
    HazardType.CROWD_CRUSH: (
        "CRITICAL crowd crush risk at {loc} (CPI {cpi:.1f}/100). Extreme density and turbulence require instant inflow halt.",
        [
            "HALT all upstream inflow gates and turnstiles feeding {loc} immediately.",
            "Open all secondary/emergency relief exits to decompress crowd pressure.",
            "Deploy PA instructions guiding front/edge groups outward in calm waves.",
            "Station medical triage team at exits for fainting, compression, or injury response.",
        ],
        "Important safety announcement: Please stop moving forward in {loc} and follow staff toward open side exits calmly.",
        "[CRITICAL] CROWD CRUSH risk {loc} ({cam}) CPI {cpi:.0f}! Halt inflow & open relief exits NOW.",
    ),
    HazardType.CROWD_SURGE: (
        "Elevated crowd surge buildup at {loc} (CPI {cpi:.1f}/100). Proactive flow control advised before critical crush band.",
        [
            "Throttle entry flow at upstream checkpoints feeding {loc}.",
            "Position marshals along bottlenecks and barriers to maintain directional lanes.",
            "Verify exit doors remain fully unlocked and free of obstructions.",
            "Monitor downstream linked cameras for spillover congestion.",
        ],
        "Attention: {loc} is experiencing heavy crowd traffic. Please slow down and use alternate open walkways.",
        "[{sev}] CROWD SURGE at {loc} ({cam}) CPI {cpi:.0f}. Slow inflow & deploy marshals.",
    ),
    HazardType.WATERLOGGING: (
        "Standing water / waterlogging detected at {loc} (severity {sev}). Slip, electrical, and vehicle-stall hazards active.",
        [
            "Cordon off affected walkway/road lane with high-visibility cones and wet-floor signage.",
            "Isolate low-level electrical sockets, junction boxes, and power cables near standing water.",
            "Alert facilities/drainage maintenance team to clear blocked drains and deploy pumps.",
            "Redirect pedestrian and vehicle traffic onto elevated dry routes.",
        ],
        "Safety notice: Waterlogging reported at {loc}. Please use dry alternate routes and watch your footing.",
        "[{sev}] WATERLOGGING at {loc} ({cam}). Cordon area, isolate power & notify drainage.",
    ),
    HazardType.UNATTENDED_ITEM: (
        "Unattended/lost item detected stationary and isolated at {loc} (severity {sev}). Treat per security SOP.",
        [
            "Do NOT touch, open, or move the unattended item.",
            "Establish a safe perimeter around the item and calmly redirect foot traffic.",
            "Review CCTV playback to identify when the item was left and check lost-property log.",
            "Escalate to security supervisor / bomb-disposal protocol if owner cannot be confirmed.",
        ],
        "Security notice: An unattended item has been located near {loc}. Please step back and contact the nearest staff member.",
        "[{sev}] UNATTENDED ITEM at {loc} ({cam}). Keep clear, cordon & verify owner.",
    ),
    HazardType.FALL: (
        "Possible human collapse / fall detected at {loc} (severity {sev}). Prolonged immobility requires immediate medical check.",
        [
            "Dispatch first-aid responder and security officer to {loc} immediately.",
            "Clear immediate crowd around the person to maintain airway and visibility.",
            "Call emergency medical services if unresponsive, injured, or unable to stand.",
            "Document incident timestamp and preserve redacted clip for audit.",
        ],
        "Attention: Medical staff requested at {loc}. Please give space and keep access lanes clear.",
        "[{sev}] FALL/COLLAPSE at {loc} ({cam}). Dispatch first aid immediately.",
    ),
    HazardType.BLOCKED_EXIT: (
        "Emergency exit or choke point obstructed at {loc} (severity {sev}). Egress capacity compromised.",
        [
            "Send security/facilities staff immediately to clear blocking objects or vehicles.",
            "Verify exit doors unlock cleanly and signage illumination is active.",
            "Temporarily divert crowd traffic to secondary clear exits until reopened.",
            "Log obstruction cause to prevent recurrence.",
        ],
        "Safety reminder: Please keep all emergency exits in {loc} clear at all times.",
        "[{sev}] BLOCKED EXIT at {loc} ({cam}). Clear obstruction immediately.",
    ),
    HazardType.RESTRICTED_ENTRY: (
        "Unauthorized entry into restricted zone at {loc} (severity {sev}).",
        [
            "Verify identity and authorization of individual(s) via intercom or patrol.",
            "Dispatch security patrol to secure entry point and inspect lock/sensor integrity.",
            "Ensure no safety hazard exists if zone contains electrical or mechanical equipment.",
            "Preserve redacted evidence record for incident audit.",
        ],
        "Security notice: {loc} is a restricted area. Unauthorized personnel must exit immediately.",
        "[{sev}] RESTRICTED ENTRY at {loc} ({cam}). Dispatch security patrol.",
    ),
    HazardType.SPILLOVER: (
        "Cross-camera crowd spillover propagating into {loc} (CPI {cpi:.1f}/100).",
        [
            "Alert supervisors covering both upstream and downstream zones immediately.",
            "Balance flow between linked corridors using temporary barricades or marshals.",
            "Monitor downstream CPI closely to prevent cascading bottleneck formation.",
            "Keep connecting emergency exits clear.",
        ],
        "Attention: Crowd traffic is redirecting toward {loc}. Please follow staff guidance calmly.",
        "[{sev}] SPILLOVER into {loc} ({cam}) CPI {cpi:.0f}. Coordinate linked-zone flow.",
    ),
    HazardType.VIOLENCE: (
        "Possible fight / physical altercation detected at {loc} (severity {sev}). Immediate security intervention required.",
        [
            "Dispatch nearest trained security team immediately to de-escalate safely.",
            "Review live 20s pre/post incident clip to assess weapon involvement before direct approach.",
            "Keep bystanders clear of the altercation zone and summon medical aid if injuries occur.",
            "Preserve SHA-256 hashed clip and escalate to law enforcement if assault continues.",
        ],
        "Security notice: Security personnel are requested immediately at {loc}. Please step back from the area.",
        "[{sev}] FIGHT/VIOLENCE at {loc} ({cam}). Dispatch security now & check clip.",
    ),
    HazardType.STAMPEDE_PANIC: (
        "Sudden stampede / panic scatter detected at {loc} (CPI {cpi:.1f}/100). Immediate crowd calming & egress control critical.",
        [
            "HALT all incoming crowd gates and open every secondary exit immediately.",
            "Broadcast calm, clear PA evacuation instructions to slow directional surges.",
            "Check upstream cameras immediately for the trigger hazard (fire, smoke, altercation, loud noise).",
            "Position medical triage teams at all downstream exits for falls or trample injuries.",
        ],
        "Urgent safety announcement: Please stay calm, do NOT run, and walk steadily toward the nearest open exit.",
        "[CRITICAL] PANIC/STAMPEDE scatter at {loc} ({cam}) CPI {cpi:.0f}! Open exits & check trigger.",
    ),
    HazardType.WEAPON: (
        "CRITICAL armed threat / weapon detected at {loc} (severity {sev}). Do NOT confront directly; initiate lockdown & emergency dispatch.",
        [
            "Call law enforcement / emergency services immediately and share camera location & redacted 20s clip.",
            "Initiate shelter-in-place / zone lockdown protocol and restrict entry to affected corridor.",
            "Keep unarmed staff and bystanders well back; monitor subject movement across linked cameras.",
            "Preserve SHA-256 hashed evidence snapshots and video clip for police forensics.",
        ],
        "Urgent security alert: Please move immediately away from {loc} into the nearest secure room and await official instructions.",
        "[CRITICAL] WEAPON detected at {loc} ({cam})! Lockdown zone & call police NOW.",
    ),
}

_PLAYBOOKS_HI_SUMMARY = {
    HazardType.FIRE: "{loc} पर आग का खतरा पाया गया ({sev}, CPI {cpi:.1f})। तुरंत निकासी करें।",
    HazardType.SMOKE: "{loc} पर धुआँ देखा गया ({sev}, CPI {cpi:.1f})। सुरक्षा टीम तुरंत जाँच करे।",
    HazardType.CROWD_CRUSH: "{loc} पर गंभीर भीड़ दबाव ({cpi:.1f}/100)। तुरंत प्रवेश रोकें और निकास द्वार खोलें।",
    HazardType.CROWD_SURGE: "{loc} पर भीड़ तेजी से बढ़ रही है (CPI {cpi:.1f})। प्रवाह नियंत्रित करें।",
    HazardType.WATERLOGGING: "{loc} पर जलभराव पाया गया ({sev})। क्षेत्र को घेरें और बिजली बंद करें।",
    HazardType.UNATTENDED_ITEM: "{loc} पर लावारिस वस्तु मिली ({sev})। इसे न छुएँ और सुरक्षा घेरा बनाएँ।",
    HazardType.FALL: "{loc} पर व्यक्ति गिरने/बेहोशी की आशंका ({sev})। तुरंत प्राथमिक उपचार भेजें।",
    HazardType.BLOCKED_EXIT: "{loc} पर आपातकालीन निकास बाधित है ({sev})। तुरंत रास्ता खाली कराएँ।",
    HazardType.RESTRICTED_ENTRY: "{loc} प्रतिबंधित क्षेत्र में अनधिकृत प्रवेश ({sev})।",
    HazardType.SPILLOVER: "{loc} में अन्य कैमरे से भीड़ का प्रवाह बढ़ रहा है (CPI {cpi:.1f})।",
    HazardType.VIOLENCE: "{loc} पर मारपीट/झगड़े की आशंका ({sev})। तुरंत सुरक्षा टीम भेजें।",
    HazardType.STAMPEDE_PANIC: "{loc} पर भगदड़/दहशत का संकेत (CPI {cpi:.1f})। शांत रहने की घोषणा करें और सभी निकास खोलें।",
    HazardType.WEAPON: "{loc} पर हथियार/खतरनाक वस्तु पाई गई ({sev})। तुरंत पुलिस को सूचना दें और क्षेत्र लॉकडाउन करें।",
}

_PLAYBOOKS_TA_SUMMARY = {
    HazardType.FIRE: "{loc} பகுதியில் தீ அபாயம் கண்டறியப்பட்டது ({sev}, CPI {cpi:.1f}). உடனடியாக வெளியேறவும்.",
    HazardType.SMOKE: "{loc} பகுதியில் புகை கண்டறியப்பட்டது ({sev}, CPI {cpi:.1f}). பாதுகாப்பு குழு சரிபார்க்கவும்.",
    HazardType.CROWD_CRUSH: "{loc} பகுதியில் தீவிர கூட்ட நெரிசல் (CPI {cpi:.1f}/100). நுழைவை உடனே நிறுத்தவும்.",
    HazardType.CROWD_SURGE: "{loc} பகுதியில் கூட்டம் அதிகரிக்கிறது (CPI {cpi:.1f}). ஓட்டத்தை கட்டுப்படுத்தவும்.",
    HazardType.WATERLOGGING: "{loc} பகுதியில் நீர் தேக்கம் கண்டறியப்பட்டது ({sev}). பாதையை மாற்றி பாதுகாக்கவும்.",
    HazardType.UNATTENDED_ITEM: "{loc} பகுதியில் உரிமையற்ற பொருள் உள்ளது ({sev}). தொட வேண்டாம், பாதுகாப்பு வளையம் அமைக்கவும்.",
    HazardType.FALL: "{loc} பகுதியில் ஒருவர் விழுந்துள்ளதாக கண்டறியப்பட்டது ({sev}). முதலுதவி குழுவை அனுப்பவும்.",
    HazardType.BLOCKED_EXIT: "{loc} அவசர வெளியேறும் வழி தடுக்கப்பட்டுள்ளது ({sev}). உடனே அகற்றவும்.",
    HazardType.RESTRICTED_ENTRY: "{loc} தடைசெய்யப்பட்ட பகுதியில் அனுமதியற்ற நுழைவு ({sev}).",
    HazardType.SPILLOVER: "{loc} பகுதிக்கு அருகிலுள்ள கேமராவிலிருந்து கூட்ட நெரிசல் பரவுகிறது (CPI {cpi:.1f}).",
    HazardType.VIOLENCE: "{loc} பகுதியில் மோதல்/சண்டை கண்டறியப்பட்டது ({sev}). பாதுகாப்பு குழுவை உடனே அனுப்பவும்.",
    HazardType.STAMPEDE_PANIC: "{loc} பகுதியில் திடீர் பதற்றம்/நெரிசல் ஓட்டம் (CPI {cpi:.1f}). அனைத்து வழிகளையும் திறக்கவும்.",
    HazardType.WEAPON: "{loc} பகுதியில் ஆயுதம் கண்டறியப்பட்டது ({sev}). உடனே காவல்துறையை தொடர்புகொண்டு பகுதியை மூடவும்.",
}


def get_offline_playbook(req: PlaybookRequest) -> PlaybookResponse:
    """Deterministic multilingual (EN/HI/TA) emergency response playbook."""
    tmpl = _PLAYBOOKS_EN.get(req.hazard_type, _PLAYBOOKS_EN[HazardType.CROWD_SURGE])
    fmt = {
        "loc": req.location_label,
        "sev": req.severity.value,
        "cam": req.camera_id,
        "cpi": req.cpi_score,
    }
    summary = tmpl[0].format(**fmt)
    pa = tmpl[2].format(**fmt)
    sms = tmpl[3].format(**fmt)[:160]
    actions = list(tmpl[1])

    if req.language == PlaybookLanguage.HI and req.hazard_type in _PLAYBOOKS_HI_SUMMARY:
        summary = _PLAYBOOKS_HI_SUMMARY[req.hazard_type].format(**fmt)
    elif req.language == PlaybookLanguage.TA and req.hazard_type in _PLAYBOOKS_TA_SUMMARY:
        summary = _PLAYBOOKS_TA_SUMMARY[req.hazard_type].format(**fmt)

    return PlaybookResponse(
        hazard_type=req.hazard_type,
        severity=req.severity,
        language=req.language,
        provider_used=LLMProviderUsed.LOCAL_OFFLINE,
        situation_summary=summary,
        immediate_actions=actions,
        pa_announcement=pa,
        sms_dispatch=sms,
    )
