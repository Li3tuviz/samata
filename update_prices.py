#!/usr/bin/env python3
"""
Kasdienis furnitūros kainų (PLN) atnaujinimas iš sklep.agamet.pl į index.html.
Skriptas perskaito hardwareUrls iš index.html, atsiunčia kiekvienos prekės puslapį,
ištraukia naujausią kainą (PLN) pagal pasirinktą variantą (ilgį / spalvą)
ir atnaujina DEFAULT_PRICING.hardwarePricesPln masyvą faile index.html.
"""

import html as html_lib
import re
import time
import urllib.request
from pathlib import Path

INDEX_PATH = Path("index.html")

# Variantų paieškos taisyklės raktams, kurių vienoje nuorodoje yra keli variantai
VARIANT_MATCHERS = {
    "profile_sfl101a_6mm_2200": ["2,20", "2.20"],
    "profile_sfl101a_2200": ["2,20", "2.20"],
    "profile_sfl101a_3000": ["3,00", "3.00", "3 mb"],
    "profile_sfl101a_10mm_3000": ["3 mb", "3,00", "3.00"],
    "profile_sfl101a_rb_6mm_2200": ["2.20", "2,20"],
    "profile_sfl101a_rb_2200": ["2.20", "2,20"],
    "profile_sfl101a_rb_3000": ["3.00", "3,00"],
    "profile_sfl101a_rb_10mm_3000": ["3m", "3,00", "3.00"],
    "threshold_ps60al_chrome": ["2m", "2 m", "2mb"],
    "threshold_ps60al_steel": ["stal szczotkowana 2m", "2m"],
    "threshold_ps60al_black": ["2m", "2 m"],
    "threshold_ps60al_gold": ["1mb", "1m", "1 m"],
    "threshold_ps60al_graphite": ["1mb", "1m", "1 m"],
    "thresh_conn_sf20_chrome": ["chrom"],
    "thresh_conn_sf20_steel": ["stal szczotkowana"],
    "seal_ps10m_2000": ["200 cm"],
    "seal_ps10m_2500": ["250 cm"],
    "seal_ps10m_chrom_2500": ["250 cm"],
    "seal_ps16": ["250 cm"],
    "seal_ips16": ["250 cm"],
    "stab_sr111_chrome": ["chrom"],
    "stab_sr111_steel": ["stal szczotkowana"],
    "stab_sfm010_l_chrome": ["chrom"],
    "stab_sfm010_l_steel": ["stal szczotkowana"],
    "stab_sfm010_r_chrome": ["chrom"],
    "stab_sfm010_r_steel": ["stal szczotkowana"],
    "knob_sk39_chrome": ["chrom"],
    "knob_sk39_steel": ["stal szczotkowana"],
    "clamp_gc90b1_chrome": ["chrom"],
    "clamp_gc90b1_steel": ["stal szczotkowana"],
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; D2DPriceUpdater/1.0; +https://github.com/Li3tuviz/samata)",
    "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
}


def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        try:
            return raw.decode(charset, errors="replace")
        except LookupError:
            return raw.decode("utf-8", errors="replace")


def extract_variant_prices(page_html: str) -> list[tuple[str, float]]:
    """
    Iš Agamet produkto puslapio ištraukia visus (varianto_pavadinimas, kaina_PLN) įrašus.
    """
    results: list[tuple[str, float]] = []

    # Agamet krepšelio mygtukuose būna varianto pavadinimas ir kaina: e.g. "chrom błyszczący 60.00 zł"
    clean_text = re.sub(r"<[^>]+>", " ", page_html)
    clean_text = html_lib.unescape(clean_text)
    clean_text = re.sub(r"\s+", " ", clean_text)

    # Ieškome blokų tarp "DODAJ DO KOSZYKA" ir "DOSTĘPNOŚĆ"
    section_match = re.search(r"DODAJ DO KOSZYKA(.*?)(?:DOSTĘPNOŚĆ|OPIS PRODUKTU|DANE TECHNICZNE)", clean_text, re.I)
    search_zone = section_match.group(1) if section_match else clean_text

    for m in re.finditer(r"([^\d]{2,70}?)(\d[\d\s,]*[.,]\d{2})\s*zł", search_zone, re.I):
        label = m.group(1).strip(" -:|\t\n\r")
        raw_num = m.group(2).replace(" ", "")
        if "," in raw_num and "." in raw_num:
            raw_num = raw_num.replace(",", "")
        else:
            raw_num = raw_num.replace(",", ".")
        price_val = float(raw_num)
        if price_val > 0 and "razem" not in label.lower() and "koszyk baseny" not in label.lower():
            results.append((label, price_val))

    return results


def pick_price(key: str, variants: list[tuple[str, float]]) -> float | None:
    if not variants:
        return None
    if len(variants) == 1:
        return variants[0][1]

    keywords = VARIANT_MATCHERS.get(key)
    if keywords:
        for kw in keywords:
            for label, price in variants:
                if kw.lower() in label.lower():
                    return price

    # Pagal nutylėjimą imame pirmą variantą (pvz. standartinį 8 mm / 250 cm / chromą)
    return variants[0][1]


def main() -> None:
    if not INDEX_PATH.exists():
        raise FileNotFoundError("Nerastas index.html")

    content = INDEX_PATH.read_text(encoding="utf-8")

    urls_block_match = re.search(r"hardwareUrls:\s*\{([\s\S]*?)\n\s*\},", content)
    if not urls_block_match:
        raise RuntimeError("Nepavyko rasti hardwareUrls bloko faile index.html")

    url_pairs = re.findall(r"([a-zA-Z0-9_]+):\s*'(https://[^']+)'", urls_block_match.group(1))
    print(f"Rasta nuorodų patikrinimui: {len(url_pairs)}")

    cache: dict[str, list[tuple[str, float]]] = {}
    updated_count = 0

    for key, url in url_pairs:
        if url not in cache:
            try:
                page = fetch_html(url)
                cache[url] = extract_variant_prices(page)
                time.sleep(0.35)
            except Exception as exc:
                print(f"[KLAIDA] {key} ({url}): {exc}")
                cache[url] = []

        new_price = pick_price(key, cache[url])
        if new_price is None:
            print(f"[PRALEISTA] {key}: nepavyko nuskaityti kainos iš {url}")
            continue

        # Atnaujiname reikšmę faile index.html (jei kaina sveika, rašome be .00)
        formatted_price = str(int(new_price)) if new_price.is_integer() else f"{new_price:.2f}"
        pattern = re.compile(rf"(\b{re.escape(key)}:\s*)(\d+(?:\.\d+)?)(,)")
        new_content, count = pattern.subn(rf"\g<1>{formatted_price}\g<3>", content, count=1)
        if count > 0 and new_content != content:
            content = new_content
            updated_count += 1
            print(f"[ATNAUJINTA] {key} -> {formatted_price} PLN")
        else:
            print(f"[OK] {key} = {formatted_price} PLN")

    if updated_count > 0:
        INDEX_PATH.write_text(content, encoding="utf-8")
        print(f"Iš viso atnaujinta kainų: {updated_count}")
    else:
        print("Visos kainos jau aktualios, pakeitimų nereikėjo.")


if __name__ == "__main__":
    main()
