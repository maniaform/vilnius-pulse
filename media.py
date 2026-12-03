import os
import random
import requests

def sukurti_paveiksleli(aprasymas, failo_vardas):
    os.makedirs("images", exist_ok=True)
    pilnas_kelias = f"images/{failo_vardas}.jpg"

    tavily_key = os.environ.get("TAVILY_API_KEY")
    if tavily_key:
        try:
            tavily_url = "".join(["https://", "api.tavily", ".com/search"])
            payload = {
                "api_key": tavily_key,
                "query": f"{aprasymas} concert music art event photography",
                "include_images": True,
                "max_results": 6
            }
            res = requests.post(tavily_url, json=payload, timeout=15)
            nuotraukos = res.json().get("images", [])
            random.shuffle(nuotraukos)
            for img_url in nuotraukos:
                if any(w in img_url.lower() for w in ["logo", "icon", "poster", "banner", ".svg"]):
                    continue
                try:
                    img_res = requests.get(img_url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
                    if img_res.ok and "image" in img_res.headers.get("Content-Type", "") and len(img_res.content) > 15000:
                        with open(pilnas_kelias, "wb") as f:
                            f.write(img_res.content)
                        print(f"Parsiųsta Tavily nuotrauka: {img_url[:50]}")
                        return pilnas_kelias
                except Exception:
                    continue
        except Exception as e:
            print("Tavily klaida:", e)

    # Atsarginis variantas su teisingu /seed/ keliu
    try:
        seed = random.randint(1, 10000)
        picsum_url = "".join(["https://", "picsum.photos", "/seed/", str(seed), "/800/800"])
        atsarginis = requests.get(picsum_url, timeout=15, allow_redirects=True)
        if atsarginis.ok and len(atsarginis.content) > 10000:
            with open(pilnas_kelias, "wb") as f:
                f.write(atsarginis.content)
            print("Parsiųsta atsarginė Picsum nuotrauka")
            return pilnas_kelias
    except Exception as e:
        print("Picsum klaida:", e)

    return pilnas_kelias
