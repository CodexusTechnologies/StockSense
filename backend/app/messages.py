"""Alert wording for e-mail, SMS and WhatsApp in the three dashboard languages."""

TEXT = {
    "STOCK_LOW": ("Low stock: {item}, {qty} left in {bin}", "{item} අඩු වෙමින් පවතී: {bin} හි {qty} ක් ඉතිරියි", "{item} குறைந்து வருகிறது: {bin} இல் {qty} மீதம்"),
    "STOCK_OUT": ("Out of stock: {item} in {bin}", "{bin} හි {item} අවසන් වී ඇත", "{bin} இல் {item} தீர்ந்துவிட்டது"),
    "ANOMALY_UNAUTHENTICATED_REMOVAL": ("{taken} x {item} taken from {bin} without a staff card", "කාර්ය මණ්ඩල කාඩ්පතක් නොමැතිව {bin} වෙතින් {item} {taken} ක් ඉවත් කර ඇත", "ஊழியர் அட்டை இல்லாமல் {bin} இலிருந்து {item} {taken} எடுக்கப்பட்டது"),
    "ANOMALY_BULK_REMOVAL": ("Large removal: {who} took {taken} x {item} from {bin}", "විශාල ඉවත් කිරීමක්: {who} විසින් {bin} වෙතින් {item} {taken} ක් ගෙන ඇත", "பெரிய அளவு எடுப்பு: {who} {bin} இலிருந்து {item} {taken} எடுத்தார்"),
    "ANOMALY_OFF_HOURS_REMOVAL": ("{who} took {taken} x {item} from {bin} outside opening hours", "වැඩ කරන වේලාවෙන් පිටත {who} විසින් {bin} වෙතින් {item} {taken} ක් ගෙන ඇත", "வேலை நேரத்திற்கு வெளியே {who} {bin} இலிருந்து {item} {taken} எடுத்தார்"),
    "UNUSUAL_REMOVAL": ("Unusual amount: {taken} x {item} taken from {bin}, normally about {usual}", "අසාමාන්‍ය ප්‍රමාණයක්: {bin} වෙතින් {item} {taken} ක් ගෙන ඇත, සාමාන්‍යයෙන් {usual} ක් පමණ", "வழக்கத்திற்கு மாறான அளவு: {bin} இலிருந்து {item} {taken} எடுக்கப்பட்டது, வழக்கமாக சுமார் {usual}"),
    "DISCREPANCY": ("Count does not match the record: {item} in {bin}, {qty} measured, {book} expected", "{bin} හි {item} වාර්තාවට නොගැලපේ: ගණන් කළේ {qty}, අපේක්ෂිත {book}", "{bin} இல் {item} பதிவுடன் பொருந்தவில்லை: எண்ணியது {qty}, எதிர்பார்த்தது {book}"),
    "PREDICTED_STOCKOUT": ("Likely to run out on {date}, before a new order can arrive: {item} in {bin}", "නව ඇණවුමක් පැමිණීමට පෙර {date} දින {bin} හි {item} අවසන් වනු ඇත", "புதிய ஆர்டர் வருவதற்கு முன் {date} அன்று {bin} இல் {item} தீர்ந்துவிடும்"),
    "EXPIRY_SOON": ("Expires on {date}: {item} in {bin}", "{bin} හි {item} {date} දින කල් ඉකුත් වේ", "{bin} இல் உள்ள {item} {date} அன்று காலாவதியாகிறது"),
    "EXPIRED": ("Expired on {date}, remove from use: {item} in {bin}", "{bin} හි {item} {date} දින කල් ඉකුත් වී ඇත. භාවිතයෙන් ඉවත් කරන්න", "{bin} இல் உள்ள {item} {date} அன்று காலாவதியானது. பயன்பாட்டிலிருந்து அகற்றவும்"),
    "OVER_TEMPERATURE": ("{node} is too warm: {temp} °C", "{node} උෂ්ණත්වය වැඩියි: {temp} °C", "{node} வெப்பநிலை அதிகம்: {temp} °C"),
    "HIGH_HUMIDITY": ("{node} is too humid: {hum} %", "{node} ආර්ද්‍රතාව වැඩියි: {hum} %", "{node} ஈரப்பதம் அதிகம்: {hum} %"),
    "POWER_OUTAGE": ("Power cut at {node}. Running on battery, {batt} %", "{node} හි විදුලිය බිඳ වැටී ඇත. බැටරියෙන් ක්‍රියාත්මකයි, {batt} %", "{node} இல் மின்தடை. மின்கலத்தில் இயங்குகிறது, {batt} %"),
    "LOW_BATTERY": ("{node} battery is at {batt} %", "{node} බැටරිය {batt} % කි", "{node} மின்கலம் {batt} %"),
    "SENSOR_FAULT": ("A sensor at {node} has stopped answering", "{node} හි සංවේදකයක් ප්‍රතිචාර නොදක්වයි", "{node} இல் ஒரு உணரி பதிலளிக்கவில்லை"),
    "OVERLOAD": ("{bin} is overloaded. Take some weight off", "{bin} අධික ලෙස පටවා ඇත. බර අඩු කරන්න", "{bin} அதிக சுமை. எடையைக் குறைக்கவும்"),
    "DEVICE_OFFLINE": ("{node} has stopped reporting", "{node} වාර්තා කිරීම නවතා ඇත", "{node} தகவல் அனுப்புவதை நிறுத்திவிட்டது"),
}


def render(type_: str, params: dict, lang: str = "en", item_names: dict | None = None) -> str:
    t = TEXT.get(type_)
    if not t:
        return type_
    p = {k: "?" for k in ("item", "bin", "qty", "taken", "who", "usual", "book", "date", "node", "temp", "hum", "batt")}
    p.update({k: v for k, v in params.items() if v is not None})
    if item_names and item_names.get(lang):
        p["item"] = item_names[lang]
    return t[{"en": 0, "si": 1, "ta": 2}.get(lang, 0)].format(**p)
