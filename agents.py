import os
import json
import requests
import re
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

def nuskaityti_vilnius_events():
    try:
        ve_url = "".join(["https://", "www.vilnius-events", ".lt/"])
        r = requests.get(ve_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        if r.ok:
            # Išvalome HTML žymas ir paliekame švarų renginių sąrašo tekstą
            tekstas = re.sub(r"<script.*?</script>", " ", r.text, flags=re.DOTALL)
            tekstas = re.sub(r"<style.*?</style>", " ", tekstas, flags=re.DOTALL)
            tekstas = re.sub(r"<[^>]+>", "\n", tekstas)
            eilutes = [e.strip() for e in tekstas.splitlines() if len(e.strip()) > 2]
            svari_dalis = "\n".join(eilutes)
            start = svari_dalis.find("Atraskite renginį")
            if start != -1:
                return svari_dalis[start:start + 6000]
            return svari_dalis[:6000]
    except Exception as e:
        print("Vilnius Events nuskaitymo pastaba:", e)
    return ""

def ieskoti_internete(data_str):
    tavily_key = os.environ.get("TAVILY_API_KEY")
    url = "".join(["https://", "api.", "tavily.", "com/search"])

    try:
        dt = datetime.strptime(data_str[:10], "%Y-%m-%d")
    except Exception:
        dt = datetime.now()

    menesis = MENESIAI_LT[dt.month]
    uzklausos = [
        f"koncertai spektakliai parodos Vilniuje {menesis} bilietai",
        f"site:bilietai.lt Vilnius {menesis} 2026",
        f"site:kakava.lt Vilnius {menesis} 2026"
    ]

    visi_rezultatai = []
    matyti_url = set()

    for q in uzklausos:
        try:
            payload = {
                "api_key": tavily_key,
                "query": q,
                "search_depth": "basic",
                "max_results": 6
            }
            atsakas = requests.post(url, json=payload, timeout=20)
            if atsakas.ok:
                rez_list = atsakas.json().get("results", [])
                print(f"Tavily užklausa '{q[:25]}...': rasta {len(rez_list)} šaltinių.")
                for r in rez_list:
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
        print("Tavily negrąžino jokių rezultatų.")
        return "NERASTA"

    tekstas = (
        f"Tu esi Vilniaus kultūros portalo „Vilnius Pulse“ vyriausiasis redaktorius. Šiandienos data: {data_str}.\n"
        f"Tavo užduotis – iš žemiau pateiktų paieškos rezultatų išrinkti VIENĄ konkretų, realų kultūros, muzikos, teatro ar meno renginį, "
        f"vykstantį Vilniuje šiandien arba artimiausiomis dienomis (2026 m. gruodžio mėn.).\n\n"
        f"NEGALIMA rinktis šių jau aprašytų renginių: {draudziami}\n\n"
        f"TAISYKLĖS:\n"
        f"1. Išrink konkretų renginį su aiškiu pavadinimu, vieta Vilniuje ir nuoroda (URL).\n"
        f"2. Jei tiksli valanda nenurodyta, nurodyk dieną arba mėnesį.\n"
        f"3. Tik tuo atveju, jei sąraše nėra NĖ VIENO tikro renginio pavadinimo, parašyk vieną žodį: NERASTA.\n\n"
        f"Pateik rezultatus aiškiai struktūrizuotai (Renginio pavadinimas, Data, Vieta, Nuoroda, Trumpa esmė):\n\n"
        f"{rasti_duomenys}"
    )

    messages = [{"role": "user", "content": tekstas}]
    ats = siusti_uzklausa(messages, modelis="llama-3.3-70b-versatile", temperature=0.1, max_tokens=1000)
    print("Redaktoriaus atsakymas:", ats[:150].replace("\n", " "))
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
