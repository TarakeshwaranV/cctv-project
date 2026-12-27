"""
Multilingual Emergency Playbook Templates — EN / HI / TA (Task B09)
Owner: Prem (Member B, 25% Backend)

Provides calm, verified, panic-free responder checklists, PA announcements, and
SMS dispatch texts for ALL 10 HazardType values across English, Hindi, and Tamil.
Preserves exact `get_offline_playbook(req: PlaybookRequest) -> PlaybookResponse` contract.
"""
from __future__ import annotations

from typing import Dict, List, TypedDict

from backend.core.schemas import (
    HazardType,
    LLMProviderUsed,
    PlaybookLanguage,
    PlaybookRequest,
    PlaybookResponse,
)


class _PlaybookTemplate(TypedDict):
    summary: str
    actions: List[str]
    pa: str
    sms: str


_TEMPLATES: Dict[HazardType, Dict[PlaybookLanguage, _PlaybookTemplate]] = {
    HazardType.CROWD_CRUSH: {
        PlaybookLanguage.EN: {
            "summary": "{severity} crowd crush risk at {location} (CPI {cpi:.1f}/100). Immediate flow relief required.",
            "actions": [
                "Halt all inbound entry gates feeding {location} immediately.",
                "Open all auxiliary and emergency exit routes to disperse density.",
                "Deploy stewards along perimeter to guide steady, slow outward movement.",
                "Place medical and trauma teams on immediate standby near the exit corridor.",
            ],
            "pa": "Attention everyone: please remain calm, keep your hands up to protect your chest, and move slowly toward the open side exits as guided by staff.",
            "sms": "[{severity}] CRUSH CPI {cpi:.1f} at {location} ({cam}). Halt entry, open aux exits & stage med team.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} पर {severity} भीड़ दबाव (क्रश) जोखिम (CPI {cpi:.1f}/100)। तुरंत प्रवाह कम करें।",
            "actions": [
                "{location} की ओर जाने वाले सभी प्रवेश द्वार तुरंत रोकें।",
                "भीड़ कम करने के लिए सभी वैकल्पिक और आपातकालीन निकास तुरंत खोलें।",
                "सुरक्षा कर्मचारियों को किनारे तैनात कर लोगों को धीरे-धीरे बाहर निकालें।",
                "निकास मार्ग के पास मेडिकल और एम्बुलेंस टीम को तुरंत तैयार रखें।",
            ],
            "pa": "कृपया ध्यान दें: शांत रहें, धक्का-मुक्की न करें और कर्मचारियों के निर्देशानुसार धीरे-धीरे खुले वैकल्पिक निकास द्वारों की ओर बढ़ें।",
            "sms": "[{severity}] भीड़ दबाव CPI {cpi:.1f} - {location} ({cam})। प्रवेश रोकें, सभी निकास खोलें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியில் {severity} கூட்ட நெரிசல் அபாயம் (CPI {cpi:.1f}/100). உடனடி வெளியேற்ற நடவடிக்கை தேவை.",
            "actions": [
                "{location} பகுதிக்கு செல்லும் அனைத்து நுழைவு வாயில்களையும் உடனடியாக நிறுத்தவும்.",
                "நெரிசலை குறைக்க மாற்று மற்றும் அவசர வெளியேற்ற வாயில்களை உடனே திறக்கவும்.",
                "பாதுகாப்பு ஊழியர்கள் வழியாக கூட்டத்தை அமைதியாகவும் மெதுவாகவும் வெளியேற்றவும்.",
                "வெளியேற்றப் பாதை அருகே மருத்துவக் குழுவை தயார் நிலையில் வைக்கவும்.",
            ],
            "pa": "அனைவரும் கவனிக்கவும்: தயவுசெய்து அமைதியாக இருங்கள், தள்ளாதீர்கள், ஊழியர்களின் வழிகாட்டுதலின்படி மெதுவாக திறந்திருக்கும் மாற்று வாயில்களை நோக்கி செல்லவும்.",
            "sms": "[{severity}] கூட்ட நெரிசல் CPI {cpi:.1f} - {location} ({cam}). நுழைவை நிறுத்தி மாற்று வழிகளை திறக்கவும்.",
        },
    },
    HazardType.CROWD_SURGE: {
        PlaybookLanguage.EN: {
            "summary": "{severity} crowd surge building at {location} (CPI {cpi:.1f}/100); inflow exceeds safe outflow.",
            "actions": [
                "Throttle turnstiles and pause incoming queues upstream of {location}.",
                "Open secondary gates and redirect arriving visitors via signage.",
                "Station megaphone-equipped stewards to slow walking pace smoothly.",
                "Monitor adjacent downstream cameras closely for spillover buildup.",
            ],
            "pa": "Attention visitors: please slow your pace, keep moving calmly with space around you, and follow staff toward the wider side passages.",
            "sms": "[{severity}] SURGE CPI {cpi:.1f} at {location} ({cam}). Throttle entry & open secondary gates.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} पर {severity} भीड़ वृद्धि (सर्ज) देखी गई (CPI {cpi:.1f}/100); प्रवेश निकास से अधिक है।",
            "actions": [
                "{location} से पहले प्रवेश टर्नस्टाइल की गति कम करें और कतारों को रोकें।",
                "वैकल्पिक गेट खोलें और नए आने वाले लोगों को दूसरी दिशा में भेजें।",
                "मेगाफोन के साथ कर्मचारियों को तैनात कर लोगों की चाल शांत व धीमी रखें।",
                "आसपास के अगले कैमरों पर भीड़ फैलाव (स्पिलओवर) की निगरानी बढ़ाएं।",
            ],
            "pa": "कृपया ध्यान दें: अपनी गति धीमी रखें, उचित दूरी बनाकर शांत रहें और कर्मचारियों के बताए चौड़े वैकल्पिक मार्ग का उपयोग करें।",
            "sms": "[{severity}] भीड़ वृद्धि CPI {cpi:.1f} - {location} ({cam})। प्रवेश धीमा करें, वैकल्पिक गेट खोलें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியில் {severity} கூட்ட அதிகரிப்பு (CPI {cpi:.1f}/100); உள்ளே வருவோர் எண்ணிக்கை அதிகமாக உள்ளது.",
            "actions": [
                "{location} பகுதிக்கு முன் நுழைவு வாயில் வேகத்தை குறைத்து வரிசைகளை தற்காலிகமாக நிறுத்தவும்.",
                "மாற்று வாயில்களை திறந்து புதிய பார்வையாளர்களை திசை திருப்பவும்.",
                "ஒலிபெருக்கியுடன் ஊழியர்களை நிறுத்தி நடையின் வேகத்தை மெதுவாக வைத்திருக்கவும்.",
                "அடுத்தடுத்த கேமராக்களில் கூட்டப் பரவலை தொடர்ந்து கண்காணிக்கவும்.",
            ],
            "pa": "பார்வையாளர்களே கவனிக்கவும்: மெதுவாகவும் அமைதியாகவும் நடந்து, ஊழியர்கள் காட்டும் அகலமான மாற்று பாதைகளைப் பயன்படுத்தவும்.",
            "sms": "[{severity}] கூட்ட அதிகரிப்பு CPI {cpi:.1f} - {location} ({cam}). நுழைவை குறைத்து மாற்று வழிகளை திறக்கவும்.",
        },
    },
    HazardType.FIRE: {
        PlaybookLanguage.EN: {
            "summary": "{severity} fire hazard confirmed at {location} (CPI {cpi:.1f}/100). Activate evacuation protocol.",
            "actions": [
                "Activate fire alarm panel and dispatch fire response team to {location}.",
                "Evacuate occupants calmly via nearest smoke-free emergency exits; do not use lifts.",
                "Cut power/HVAC supply to affected zone only if authorized and safe to do so.",
                "Keep emergency access lanes clear for fire engines and paramedics.",
            ],
            "pa": "Attention: a safety alert has been detected. Please remain calm, leave belongings behind, and exit steadily using the nearest marked stairs. Do not use elevators.",
            "sms": "[{severity}] FIRE at {location} ({cam}), CPI {cpi:.1f}. Trigger alarm, evacuate via stairs & call fire team.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} पर {severity} आग की घटना की पुष्टि (CPI {cpi:.1f}/100)। निकासी प्रोटोकॉल लागू करें।",
            "actions": [
                "फायर अलार्म सक्रिय करें और फायर टीम को तुरंत {location} भेजें।",
                "निकटतम धुआं-मुक्त आपातकालीन सीढ़ियों से लोगों को शांतपूर्वक बाहर निकालें; लिफ्ट न उपयोग करें।",
                "सुरक्षित और अधिकृत होने पर प्रभावित क्षेत्र की बिजली और वेंटिलेशन बंद करें।",
                "दमकल वाहनों और एम्बुलेंस के लिए मुख्य प्रवेश मार्ग खुला रखें।",
            ],
            "pa": "कृपया ध्यान दें: सुरक्षा चेतावनी सक्रिय है। घबराएं नहीं, सामान वहीं छोड़ दें और निकटतम सीढ़ियों से शांतपूर्वक बाहर निकलें। लिफ्ट का उपयोग न करें।",
            "sms": "[{severity}] आग चेतावनी - {location} ({cam}), CPI {cpi:.1f}। अलार्म बजाएं, सीढ़ियों से निकासी करें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியில் {severity} தீ விபத்து உறுதி செய்யப்பட்டுள்ளது (CPI {cpi:.1f}/100). வெளியேற்றத்தை உடனே தொடங்கவும்.",
            "actions": [
                "தீ எச்சரிக்கை அமைப்பை இயக்கி தீயணைப்புக் குழுவை உடனடியாக {location} பகுதிக்கு அனுப்பவும்.",
                "புகையில்லாத அவசரப் படிகள் வழியே மக்களை அமைதியாக வெளியேற்றவும்; லிஃப்டை பயன்படுத்த வேண்டாம்.",
                "பாதுகாப்பாக இருந்தால் பாதிக்கப்பட்ட பகுதியின் மின்சாரம் மற்றும் ஏசி இணைப்பை துண்டிக்கவும்.",
                "தீயணைப்பு வாகனங்கள் மற்றும் ஆம்புலன்ஸ் செல்லும் பாதையை தடையின்றி வைத்திருக்கவும்.",
            ],
            "pa": "கவனிக்கவும்: பாதுகாப்பு எச்சரிக்கை விடப்பட்டுள்ளது. பதற்றமடையாமல் உடமைகளை விட்டுவிட்டு அருகிலுள்ள படிகள் வழியே வெளியேறவும். லிஃப்டை பயன்படுத்த வேண்டாம்.",
            "sms": "[{severity}] தீ அபாயம் - {location} ({cam}), CPI {cpi:.1f}. எச்சரிக்கை இயக்கி படிகள் வழியே வெளியேற்றவும்.",
        },
    },
    HazardType.SMOKE: {
        PlaybookLanguage.EN: {
            "summary": "{severity} smoke plume detected at {location} (CPI {cpi:.1f}/100). Verify source immediately.",
            "actions": [
                "Dispatch fire marshal with extinguisher to inspect {location} immediately.",
                "Prepare evacuation routes and steer visitors away from hazy areas.",
                "Check HVAC dampers to prevent smoke spreading to enclosed corridors.",
                "Keep fire services on alert and escalate to full evacuation if smoke intensifies.",
            ],
            "pa": "Attention visitors: please avoid the cordoned section and walk calmly toward the well-lit open exits as directed by staff.",
            "sms": "[{severity}] SMOKE at {location} ({cam}), CPI {cpi:.1f}. Dispatch fire marshal & isolate HVAC.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} पर {severity} धुएं का पता चला है (CPI {cpi:.1f}/100)। तुरंत स्रोत की जांच करें।",
            "actions": [
                "अग्निशामक यंत्र के साथ फायर मार्शल को तुरंत {location} की जांच के लिए भेजें।",
                "निकासी मार्ग तैयार रखें और लोगों को धुएं वाले हिस्से से दूर ले जाएं।",
                "बंद गलियारों में धुआं फैलने से रोकने के लिए HVAC वेंट की जांच करें।",
                "धुआं बढ़ने पर तुरंत पूर्ण निकासी के लिए फायर सर्विस को अलर्ट रखें।",
            ],
            "pa": "कृपया ध्यान दें: धुएं की जांच जारी है। कृपया घेराबंदी वाले हिस्से से दूर रहें और कर्मचारियों के बताए खुले निकास द्वार की ओर शांतपूर्वक जाएं।",
            "sms": "[{severity}] धुआं पहचान - {location} ({cam}), CPI {cpi:.1f}। फायर मार्शल भेजें व HVAC जांचें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியில் {severity} புகை கண்டறியப்பட்டது (CPI {cpi:.1f}/100). உடனடியாக மூலத்தை சரிபார்க்கவும்.",
            "actions": [
                "தீயணைப்பானுடன் பாதுகாப்பு அதிகாரியை {location} பகுதிக்கு உடனடியாக அனுப்பவும்.",
                "வெளியேற்றப் பாதைகளை தயார் செய்து மக்களை புகை உள்ள இடத்திலிருந்து விலக்கவும்.",
                "புகை மற்ற இடங்களுக்கு பரவாமல் இருக்க ஏசி/காற்றோட்ட அமைப்பை கட்டுப்படுத்தவும்.",
                "புகை அதிகரித்தால் முழு வெளியேற்றத்திற்கு தீயணைப்புத் துறையை தயார் நிலையில் வைக்கவும்.",
            ],
            "pa": "கவனிக்கவும்: பாதுகாப்பு சோதனை நடைபெறுகிறது. தடை செய்யப்பட்ட பகுதியை தவிர்த்து, ஊழியர்களின் வழிகாட்டுதலின்படி திறந்த வெளியேற்ற வழியை நோக்கி அமைதியாக செல்லவும்.",
            "sms": "[{severity}] புகை எச்சரிக்கை - {location} ({cam}), CPI {cpi:.1f}. உடனடி ஆய்வு & காற்றோட்ட கட்டுப்பாடு தேவை.",
        },
    },
    HazardType.FALL: {
        PlaybookLanguage.EN: {
            "summary": "{severity} person fall / prolonged stillness detected at {location} (CPI {cpi:.1f}/100).",
            "actions": [
                "Dispatch nearest first-aid responder and security officer to {location} immediately.",
                "Establish a calm protective perimeter so the crowd does not step on the individual.",
                "Avoid moving the person if head/spine injury is suspected; await paramedics.",
                "Guide nearby foot traffic smoothly around the response area.",
            ],
            "pa": "Attention: medical staff are assisting a visitor ahead. Please remain calm, keep the walkway clear, and give responders space.",
            "sms": "[{severity}] FALL at {location} ({cam}), CPI {cpi:.1f}. Send first-aid team & clear crowd buffer.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} पर {severity} व्यक्ति के गिरने का संकेत मिला है (CPI {cpi:.1f}/100)।",
            "actions": [
                "निकटतम प्राथमिक चिकित्सा दल और सुरक्षा अधिकारी को तुरंत {location} भेजें।",
                "व्यक्ति के चारों ओर शांत सुरक्षा घेरा बनाएं ताकि भीड़ से चोट न लगे।",
                "सिर या रीढ़ की चोट की आशंका होने पर व्यक्ति को न हिलाएं; एम्बुलेंस की प्रतीक्षा करें।",
                "आसपास के पैदल यातायात को सुचारू रूप से दूसरी ओर से निकालें।",
            ],
            "pa": "कृपया ध्यान दें: आगे एक यात्री को चिकित्सा सहायता दी जा रही है। कृपया रास्ता खाली रखें और कर्मचारियों को काम करने के लिए जगह दें।",
            "sms": "[{severity}] व्यक्ति गिरना - {location} ({cam}), CPI {cpi:.1f}। फर्स्ट-एड टीम भेजें व भीड़ हटाएं।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியில் {severity} ஒருவர் கீழே விழுந்ததாக கண்டறியப்பட்டது (CPI {cpi:.1f}/100).",
            "actions": [
                "அருகிலுள்ள முதலுதவிக் குழு மற்றும் பாதுகாப்பு ஊழியரை உடனடியாக {location} பகுதிக்கு அனுப்பவும்.",
                "கூட்டம் நெருங்காமல் இருக்க நபரைச் சுற்றி அமைதியான பாதுகாப்பு வட்டம் அமைக்கவும்.",
                "தலை அல்லது முதுகுத்தண்டு காயம் இருக்க வாய்ப்பு இருந்தால் நபரை நகர்த்த வேண்டாம்.",
                "அருகிலுள்ள மக்களை பாதையில் இடையூறின்றி மாற்று வழியே செல்ல வழிகாட்டவும்.",
            ],
            "pa": "கவனிக்கவும்: முன்னால் ஒருவருக்கு மருத்துவ உதவி வழங்கப்படுகிறது. தயவுசெய்து அமைதியாக வழிவிட்டு, உதவிக்குழுவிற்கு இடம் கொடுக்கவும்.",
            "sms": "[{severity}] நபர் விழுந்தார் - {location} ({cam}), CPI {cpi:.1f}. முதலுதவிக் குழுவை உடனே அனுப்பவும்.",
        },
    },
    HazardType.BLOCKED_EXIT: {
        PlaybookLanguage.EN: {
            "summary": "{severity} blocked emergency exit detected at {location} (CPI {cpi:.1f}/100).",
            "actions": [
                "Send floor stewards immediately to clear the obstruction at {location}.",
                "Temporarily redirect outgoing traffic to the nearest unobstructed exit gate.",
                "Identify and relocate blocking vehicles, barriers, or stacked materials safely.",
                "Verify full exit width is clear and log clearance in the incident timeline.",
            ],
            "pa": "Attention: one exit lane is temporarily being cleared. Please remain calm and follow signs to the nearest open exit.",
            "sms": "[{severity}] BLOCKED EXIT at {location} ({cam}), CPI {cpi:.1f}. Clear obstruction & reroute flow.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} पर {severity} अवरुद्ध आपातकालीन निकास द्वार पाया गया (CPI {cpi:.1f}/100)।",
            "actions": [
                "{location} से बाधा हटाने के लिए सुरक्षा कर्मचारियों को तुरंत भेजें।",
                "अस्थायी रूप से भीड़ को निकटतम खुले निकास द्वार की ओर मोड़ें।",
                "रास्ता रोकने वाले वाहन, बैरियर या सामान को सुरक्षित रूप से हटाएं।",
                "पूरा निकास मार्ग खाली होने की पुष्टि करें और लॉग में दर्ज करें।",
            ],
            "pa": "कृपया ध्यान दें: एक निकास मार्ग को खाली कराया जा रहा है। कृपया शांत रहें और निकटतम खुले निकास के संकेतों का पालन करें।",
            "sms": "[{severity}] निकास अवरुद्ध - {location} ({cam}), CPI {cpi:.1f}। बाधा तुरंत हटाएं व मार्ग बदलें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியில் {severity} அவசர வெளியேற்ற வாயில் தடுக்கப்பட்டுள்ளது (CPI {cpi:.1f}/100).",
            "actions": [
                "{location} பகுதியில் உள்ள தடையை அகற்ற பாதுகாப்பு ஊழியர்களை உடனடியாக அனுப்பவும்.",
                "மக்களை தற்காலிகமாக அருகிலுள்ள தடையற்ற வெளியேற்ற வாயிலுக்கு திருப்பி விடவும்.",
                "வழியை மறைக்கும் வாகனங்கள் அல்லது பொருட்களை பாதுகாப்பாக அகற்றவும்.",
                "வெளியேற்றப் பாதை முழுமையாக திறந்திருப்பதை உறுதி செய்து பதிவு செய்யவும்.",
            ],
            "pa": "கவனிக்கவும்: ஒரு வெளியேற்றப் பாதை தற்காலிகமாக சீர்செய்யப்படுகிறது. அமைதியாக அருகிலுள்ள திறந்த வாயிலை நோக்கி செல்லவும்.",
            "sms": "[{severity}] வெளியேற்ற வழி அடைப்பு - {location} ({cam}), CPI {cpi:.1f}. தடையை உடனே அகற்றவும்.",
        },
    },
    HazardType.RESTRICTED_ENTRY: {
        PlaybookLanguage.EN: {
            "summary": "{severity} unauthorized entry in restricted zone at {location} (CPI {cpi:.1f}/100).",
            "actions": [
                "Dispatch nearest security officer to verify authorization at {location}.",
                "Check door access logs and confirm critical utilities remain secure.",
                "Escort unauthorized individuals calmly back to public corridors.",
                "Preserve the redacted forensic record for post-incident review.",
            ],
            "pa": "Attention: access to restricted service areas is limited to authorized staff only. Please remain in designated public zones.",
            "sms": "[{severity}] RESTRICTED ENTRY at {location} ({cam}). Dispatch security to verify.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} के प्रतिबंधित क्षेत्र में {severity} अनधिकृत प्रवेश पाया गया (CPI {cpi:.1f}/100)।",
            "actions": [
                "अनुमति जांचने के लिए निकटतम सुरक्षा अधिकारी को तुरंत {location} भेजें।",
                "दरवाजे के एक्सेस लॉग और महत्वपूर्ण उपकरणों की सुरक्षा सुनिश्चित करें।",
                "अनधिकृत व्यक्तियों को शांतपूर्वक सार्वजनिक क्षेत्र में वापस ले जाएं।",
                "घटना समीक्षा के लिए ब्लर किए गए फॉरेंसिक रिकॉर्ड सुरक्षित रखें।",
            ],
            "pa": "कृपया ध्यान दें: प्रतिबंधित सेवा क्षेत्रों में केवल अधिकृत कर्मचारियों को प्रवेश की अनुमति है। कृपया सार्वजनिक क्षेत्र में ही रहें।",
            "sms": "[{severity}] प्रतिबंधित प्रवेश - {location} ({cam})। सुरक्षा अधिकारी को जांच हेतु भेजें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} தடைசெய்யப்பட்ட பகுதியில் {severity} அனுமதியற்ற நுழைவு கண்டறியப்பட்டது (CPI {cpi:.1f}/100).",
            "actions": [
                "அனுமதியை சரிபார்க்க அருகிலுள்ள பாதுகாப்பு அதிகாரியை உடனடியாக {location} பகுதிக்கு அனுப்பவும்.",
                "கதவு அணுகல் பதிவுகளையும் முக்கிய உபகரணங்களின் பாதுகாப்பையும் சரிபார்க்கவும்.",
                "அனுமதியற்ற நபர்களை அமைதியாக பொதுப் பகுதிக்கு அழைத்துச் செல்லவும்.",
                "ஆய்வுக்காக மறைக்கப்பட்ட தடயவியல் பதிவைப் பாதுகாக்கவும்.",
            ],
            "pa": "கவனிக்கவும்: தடைசெய்யப்பட்ட சேவை பகுதிகளில் அனுமதிக்கப்பட்ட ஊழியர்களுக்கு மட்டுமே அணுகல் உண்டு. தயவுசெய்து பொதுப் பகுதிகளில் இருக்கவும்.",
            "sms": "[{severity}] அனுமதியற்ற நுழைவு - {location} ({cam}). பாதுகாப்பு அதிகாரியை உடனே அனுப்பவும்.",
        },
    },
    HazardType.WATERLOGGING: {
        PlaybookLanguage.EN: {
            "summary": "{severity} waterlogging / flood risk detected at {location} (CPI {cpi:.1f}/100).",
            "actions": [
                "Cordon off waterlogged lanes at {location} to prevent slips and vehicle stalls.",
                "Shut off low-level electrical panels if water nears floor outlets.",
                "Reroute pedestrians and vehicles to elevated dry corridors.",
                "Dispatch facilities team with drainage pumps and warning cones.",
            ],
            "pa": "Attention: standing water has been detected ahead. Please walk carefully, avoid puddles near electrical units, and use the dry side route.",
            "sms": "[{severity}] WATERLOGGING at {location} ({cam}). Cordon area, isolate floor power & deploy pumps.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} पर {severity} जलभराव की स्थिति पाई गई है (CPI {cpi:.1f}/100)।",
            "actions": [
                "फिसलन और वाहन फंसने से रोकने के लिए {location} पर घेराबंदी करें।",
                "यदि पानी बिजली के आउटलेट के पास पहुंचे तो निचले इलेक्ट्रिकल पैनल बंद करें।",
                "पैदल यात्रियों और वाहनों को सूखे व ऊंचे मार्गों पर मोड़ें।",
                "जल निकासी पंप और चेतावनी कोन के साथ मेंटेनेंस टीम भेजें।",
            ],
            "pa": "कृपया ध्यान दें: आगे जलभराव है। कृपया सावधानी से चलें, बिजली के उपकरणों के पास पानी से दूर रहें और सूखे वैकल्पिक मार्ग का उपयोग करें।",
            "sms": "[{severity}] जलभराव - {location} ({cam})। क्षेत्र घेरें, निचली बिजली बंद करें व पंप भेजें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியில் {severity} நீர் தேக்கம் / வெள்ள அபாயம் கண்டறியப்பட்டது (CPI {cpi:.1f}/100).",
            "actions": [
                "வழுக்குதல் மற்றும் வாகனங்கள் சிக்குவதை தவிர்க்க {location} பகுதியை தடுத்து நிறுத்தவும்.",
                "மின் இணைப்புகள் அருகே நீர் சென்றால் தரைமட்ட மின் கட்டுப்பாட்டை உடனே நிறுத்தவும்.",
                "மக்களையும் வாகனங்களையும் உலர்ந்த உயரமான பாதைகளுக்கு திருப்பி விடவும்.",
                "நீர் வெளியேற்றும் பம்ப் மற்றும் எச்சரிக்கை கூம்புகளுடன் பராமரிப்புக் குழுவை அனுப்பவும்.",
            ],
            "pa": "கவனிக்கவும்: முன்னால் நீர் தேங்கி உள்ளது. கவனமாக நடந்து, மின்சாரப் பெட்டிகளைத் தவிர்த்து, உலர்ந்த மாற்று வழியைப் பயன்படுத்தவும்.",
            "sms": "[{severity}] நீர் தேக்கம் - {location} ({cam}). பகுதியை தடுத்து மின்சாரத்தை நிறுத்தி பம்ப் அனுப்பவும்.",
        },
    },
    HazardType.UNATTENDED_ITEM: {
        PlaybookLanguage.EN: {
            "summary": "{severity} unattended item left stationary at {location} (CPI {cpi:.1f}/100).",
            "actions": [
                "Do NOT touch or move the item; assign security to establish a calm cordon.",
                "Ask nearby visitors gently whether anyone left or misplaced the bag.",
                "Redirect foot traffic smoothly around the cordoned spot.",
                "Escalate to supervisor / specialist inspection team if unclaimed.",
            ],
            "pa": "Attention visitors: if you have misplaced a bag near this area, please notify staff. Kindly walk around the marked space calmly.",
            "sms": "[{severity}] UNATTENDED ITEM at {location} ({cam}). Do not touch; cordon & notify supervisor.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} पर {severity} लावारिस वस्तु लंबे समय से रखी पाई गई (CPI {cpi:.1f}/100)।",
            "actions": [
                "वस्तु को छुएं या हिलाएं नहीं; सुरक्षा टीम द्वारा शांत घेराबंदी बनाएं।",
                "आसपास के लोगों से विनम्रतापूर्वक पूछें कि क्या किसी का बैग छूट गया है।",
                "पैदल यात्रियों को घेराबंदी वाले स्थान के आसपास से सुरक्षित निकालें।",
                "दावेदार न मिलने पर सुपरवाइजर और विशेषज्ञ जांच टीम को सूचित करें।",
            ],
            "pa": "कृपया ध्यान दें: यदि किसी यात्री का बैग यहां छूट गया हो तो कृपया कर्मचारियों को बताएं। बाकी लोग चिन्हित स्थान से दूर रहकर आगे बढ़ें।",
            "sms": "[{severity}] लावारिस वस्तु - {location} ({cam})। न छुएं; घेराबंदी कर सुपरवाइजर को सूचित करें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியில் {severity} உரிமையற்ற பொருள் நீண்ட நேரமாக உள்ளது (CPI {cpi:.1f}/100).",
            "actions": [
                "பொருளை தொடவோ நகர்த்தவோ வேண்டாம்; பாதுகாப்பு ஊழியர்கள் அமைதியான வளையம் அமைக்கவும்.",
                "அருகில் உள்ளவர்களிடம் யாருடைய பையாவது தவறிவிட்டதா என மெதுவாக விசாரிக்கவும்.",
                "மக்களை தடை செய்யப்பட்ட இடத்தைச் சுற்றி அமைதியாக வழிநடத்தவும்.",
                "உரிமையாளர் கிடைக்கவில்லை என்றால் மேற்பார்வையாளர் / நிபுணர் குழுவிற்கு தெரிவிக்கவும்.",
            ],
            "pa": "பார்வையாளர்களே கவனிக்கவும்: இப்பகுதியில் யாருடைய பையாவது தவறிவிட்டிருந்தால் ஊழியர்களிடம் தெரிவிக்கவும். மற்றவர்கள் குறியிடப்பட்ட இடத்தைத் தவிர்த்து நடக்கவும்.",
            "sms": "[{severity}] உரிமையற்ற பொருள் - {location} ({cam}). தொட வேண்டாம்; சுற்றி வளையம் அமைக்கவும்.",
        },
    },
    HazardType.SPILLOVER: {
        PlaybookLanguage.EN: {
            "summary": "{severity} cross-camera crowd spillover detected moving into {location} (CPI {cpi:.1f}/100).",
            "actions": [
                "Alert supervisors at both upstream and downstream cameras simultaneously.",
                "Open buffer zones or alternate corridors ahead of {location} to absorb flow.",
                "Balance gate throughput so congestion does not cascade to linked exits.",
                "Monitor correlated camera feeds continuously until CPI falls below 40.",
            ],
            "pa": "Attention: to keep walkways comfortable, please follow staff directions and spread evenly across all open corridors.",
            "sms": "[{severity}] SPILLOVER CPI {cpi:.1f} into {location} ({cam}). Open buffer corridors & coordinate gates.",
        },
        PlaybookLanguage.HI: {
            "summary": "{location} की ओर {severity} मल्टी-कैमरा भीड़ फैलाव (स्पिलओवर) देखा गया (CPI {cpi:.1f}/100)।",
            "actions": [
                "पिछले और अगले दोनों कैमरों के सुपरवाइजरों को एक साथ सतर्क करें।",
                "प्रवाह संभालने के लिए {location} से पहले बफर क्षेत्र और वैकल्पिक गलियारे खोलें।",
                "गेट क्षमता संतुलित करें ताकि जुड़े हुए निकास द्वारों पर दबाव न बढ़े।",
                "CPI 40 से नीचे आने तक दोनों संबंधित कैमरों की निरंतर निगरानी करें।",
            ],
            "pa": "कृपया ध्यान दें: सुगम आवाजाही के लिए कृपया कर्मचारियों के निर्देशानुसार सभी खुले गलियारों में समान रूप से आगे बढ़ें।",
            "sms": "[{severity}] भीड़ स्पिलओवर CPI {cpi:.1f} - {location} ({cam})। वैकल्पिक गलियारे खोलें।",
        },
        PlaybookLanguage.TA: {
            "summary": "{location} பகுதியை நோக்கி {severity} கூட்டப் பரவல் (ஸ்பில்ஓவர்) கண்டறியப்பட்டது (CPI {cpi:.1f}/100).",
            "actions": [
                "முந்தைய மற்றும் அடுத்த கேமராக்களின் மேற்பார்வையாளர்களுக்கு ஒரே நேரத்தில் தகவல் அனுப்பவும்.",
                "கூட்டத்தை சமாளிக்க {location} பகுதிக்கு முன் மாற்று பாதைகளையும் காத்திருப்பு பகுதிகளையும் திறக்கவும்.",
                "இணைக்கப்பட்ட வாயில்களில் நெரிசல் ஏற்படாதவாறு நுழைவு ஓட்டத்தை சமநிலைப்படுத்தவும்.",
                "CPI 40க்கு கீழே குறையும் வரை இரு கேமராக்களையும் தொடர்ந்து கண்காணிக்கவும்.",
            ],
            "pa": "கவனிக்கவும்: வசதியான இயக்கத்திற்காக ஊழியர்களின் வழிகாட்டுதலைப் பின்பற்றி திறந்திருக்கும் அனைத்து பாதைகளிலும் சீராக செல்லவும்.",
            "sms": "[{severity}] கூட்டப் பரவல் CPI {cpi:.1f} - {location} ({cam}). மாற்று பாதைகளை உடனே திறக்கவும்.",
        },
    },
}


def get_offline_playbook(req: PlaybookRequest) -> PlaybookResponse:
    """Return calm, verified offline EN / HI / TA playbook for any HazardType."""
    by_lang = _TEMPLATES.get(req.hazard_type, _TEMPLATES[HazardType.CROWD_SURGE])
    tpl = by_lang.get(req.language, by_lang[PlaybookLanguage.EN])
    fmt = {
        "severity": req.severity.value,
        "location": req.location_label or req.camera_id,
        "cam": req.camera_id,
        "cpi": float(req.cpi_score),
    }
    return PlaybookResponse(
        hazard_type=req.hazard_type,
        severity=req.severity,
        language=req.language,
        provider_used=LLMProviderUsed.LOCAL_OFFLINE,
        situation_summary=tpl["summary"].format(**fmt),
        immediate_actions=[step.format(**fmt) for step in tpl["actions"]],
        pa_announcement=tpl["pa"].format(**fmt),
        sms_dispatch=tpl["sms"].format(**fmt),
    )
