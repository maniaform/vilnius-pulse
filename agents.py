import os
import json
import requests
from datetime import datetime, timedelta
from storage import nuskaityti_faila

API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_URL = "".join(["https://", "api.groq.com", "/openai/v1/chat/completions"])

MENESIAI_LT = {
    1: "sausio", 2: "vasario", 3: "kovo", 4: "balandžio",
    5: "gegužės", 6: "birželio", 7: "liepos", 8: "rugpjūčio",
    9: "rugsėjo", 10: "spalio", 11: "lapkričio", 12: "gruodžio"
}

def formatuoti_data_lt(data_str):
    try:
        dt = datetime.strptime(data_str[:10], "%Y-%m-%d")
        return f"{MENESIAI_LT[dt.month]} {dt.day}"
    except Exception:
        return data_str

def siusti_uzklausa(messages, modelis="openai/gpt-oss-120b", temperature=0.2, json_mode=False, max_tokens=900):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": modelis,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
        
    atsakas = requests.post(GROQ_URL, headers=headers, json=payload, timeout=45)
    if not atsakas.ok:
        print("Groq klaidos detalės:", atsakas.text)
    atsakas.raise_for_status()
    return atsakas.json()["choices"][0]["message"]["content"]

def ieskoti_internete(data_str):
    tavily_key = os.environ.get("TAVILY_API_KEY")
    url = "https://" + "api." + "tavily." + "com/search"

    try:
        dt = datetime.strptime(data_str[:10], "%Y-%m-%d")
    except Exception:
        dt = datetime.now()

    datos_lt = [
        f"{MENESIAI_LT[dt.month]} {dt.day}",
        f"{MENESIAI_LT[(dt + timedelta(days=1)).month]} {(dt + timedelta(days=1)).day}",
        f"{MENESIAI_LT[(dt + timedelta(days=2)).month]} {(dt + timedelta(days=2)).day}"
    ]

    uzklausos = [
        f"renginiai koncertai parodos spektakliai Vilniuje {datos_lt[0]} {datos_lt[1]}",
        f"site:bilietai.lt OR site:kakava.lt OR site:govilnius.lt Vilnius renginiai {datos_lt[1]} {datos_lt[2]}",
        f"kas vyksta Vilniuje savaitgali koncertas paroda {datos_lt[0]}"
    ]

    visi_rezultatai = []
    matyti_url = set()

    for q in uzklausos:
        try:
            payload = {
                "api_key": tavily_key,
                "query": q,
                "search_depth": "advanced",
                "max_results": 6
            }
            atsakas = requests.post(url, json=payload, timeout=20)
            if atsakas.ok:
                for r in atsakas.json().get("results", []):
                    u = r.get("url", "")
                    if u and u not in matyti_url:
                        matyti_url.add(u)
                        visi_rezultatai.append(f"- {r.get('title', '')} (URL: {u}): {r.get('content', '')[:650]}")
        except Exception as e:
            print("Tavily paieškos pastaba:", e)

    return "\n".join(visi_rezultatai)

def rasti_rengini(data_str, draudziami):
    rasti_duomenys = ieskoti_internete(data_str)
    if not rasti_duomenys.strip():
        return "NERASTA"

    sablonas = nuskaityti_faila("prompts/redaktorius.txt")
    tekstas = sablonas.replace("{siandienos_data}", data_str)
    tekstas = tekstas.replace("{draudziami_renginiai}", draudziami)
    tekstas += (
        f"\n\nSVARBI TAISYKLĖ: Jei pateiktuose šaltiniuose tikrai nėra nė vieno konkretaus renginio su pavadinimu ir vieta, "
        f"grąžink TIK vieną žodį: NERASTA. Niekada nerašyk, kad Vilniuje nevyksta renginiai.\n\n"
        f"Štai ką radome internete:\n{rasti_duomenys}"
    )
    
    messages = [{"role": "user", "content": tekstas}]
    ats = siusti_uzklausa(messages, modelis="openai/gpt-oss-120b", temperature=0.1, max_tokens=900)
    return ats.strip()

def parasyti_straipsni(faktai):
    if not faktai or "NERASTA" in faktai.upper() or len(faktai.strip()) < 40:
        raise ValueError("Nerasta patikimų renginio faktų – straipsnis nebus generuojamas.")

    sablonas = nuskaityti_faila("prompts/zurnalistas.txt")
    tekstas = sablonas.replace("{faktai}", faktai)
    nurodymas = (
        '\n\nGRIEŽTA TAISYKLĖ: Rašyk TIK apie konkretų, tikrą renginį iš pateiktų faktų. '
        'Draudžiama rašyti straipsnius apie „kultūros tuštumą“ ar kad renginių nėra. '
        'Grąžink TIK gryną JSON objektą be jokio papildomo teksto su šiais raktais: '
        '"event_name", "event_name_en", "event_date", "event_date_en", "location", "location_en", '
        '"title", "title_en", "summary", "summary_en", "content", "content_en", "source_url", "image_prompt".'
    )
    messages = [{"role": "user", "content": tekstas + nurodymas}]
    atsakas = siusti_uzklausa(
        messages, 
        modelis="openai/gpt-oss-120b", 
        temperature=0.4, 
        json_mode=True, 
        max_tokens=3500
    )
    rez = json.loads(atsakas)

    # Saugiklis: jei DI sugeneravo netikslią arba blokuojamą vidinę vilnius-events.lt nuorodą
    raw_url = (rez.get("source_url") or "").strip()
    if not raw_url.startswith("http") or ("vilnius-events.lt/" in raw_url and len(raw_url) > 32):
        rez["source_url"] = "https://www.vilnius-events.lt"

    return rez
