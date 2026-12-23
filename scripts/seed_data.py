"""Reproducible synthetic travel data generator with EN/HI/GU translations.

Usage:
    python -m scripts.seed_data --packages 10000 --seed 42
"""

import argparse
import random
import time
from datetime import date, timedelta
from decimal import Decimal

from faker import Faker
from sqlalchemy import func, insert, select

from app.database import SessionLocal
from app.models.destination import Destination
from app.models.package import TourPackage

# Curated multilingual destination catalog (50 destinations).
# Tuple: (en_name, hi_name, gu_name, en_state, hi_state, gu_state, en_country, hi_country, gu_country, pop)
DESTINATIONS: list[tuple[str, str, str, str, str, str, str, str, str, int]] = [
    ("Goa", "गोवा", "ગોવા", "Goa", "गोवा", "ગોવા", "India", "भारत", "ભારત", 98),
    (
        "Manali",
        "मनाली",
        "મનાલી",
        "Himachal Pradesh",
        "हिमाचल प्रदेश",
        "હિમાચલ પ્રદેશ",
        "India",
        "भारत",
        "ભારત",
        95,
    ),
    (
        "Shimla",
        "शिमला",
        "શિમલા",
        "Himachal Pradesh",
        "हिमाचल प्रदेश",
        "હિમાચલ પ્રદેશ",
        "India",
        "भारत",
        "ભારત",
        90,
    ),
    ("Jaipur", "जयपुर", "જયપુર", "Rajasthan", "राजस्थान", "રાજસ્થાન", "India", "भारत", "ભારત", 94),
    ("Udaipur", "उदयपुर", "ઉદયપુર", "Rajasthan", "राजस्थान", "રાજસ્થાન", "India", "भारत", "ભારત", 92),
    (
        "Kashmir",
        "कश्मीर",
        "કાશ્મીર",
        "Jammu & Kashmir",
        "जम्मू और कश्मीर",
        "જમ્મુ અને કાશ્મીર",
        "India",
        "भारत",
        "ભારત",
        97,
    ),
    ("Ladakh", "लद्दाख", "લદ્દાખ", "Ladakh", "लद्दाख", "લદ્દાખ", "India", "भारत", "ભારત", 93),
    ("Kerala", "केरल", "કેરળ", "Kerala", "केरल", "કેરળ", "India", "भारत", "ભારત", 96),
    (
        "Darjeeling",
        "दार्जिलिंग",
        "દાર્જિલિંગ",
        "West Bengal",
        "पश्चिम बंगाल",
        "પશ્ચિમ બંગાળ",
        "India",
        "भारत",
        "ભારત",
        86,
    ),
    (
        "Rishikesh",
        "ऋषिकेश",
        "ઋષિકેશ",
        "Uttarakhand",
        "उत्तराखंड",
        "ઉત્તરાખંડ",
        "India",
        "भारत",
        "ભારત",
        89,
    ),
    (
        "Andaman",
        "अंडमान",
        "આંદામાન",
        "Andaman & Nicobar",
        "अंडमान और निकोबार",
        "આંદામાન અને નિકોબાર",
        "India",
        "भारत",
        "ભારત",
        91,
    ),
    ("Dubai", "दुबई", "દુબઈ", "Dubai", "दुबई", "દુબઈ", "UAE", "संयुक्त अरब अमीरात", "સંયુક્ત આરબ અમીરાત", 99),
    ("Bali", "बाली", "બાલી", "Bali", "बाली", "બાલી", "Indonesia", "इंडोनेशिया", "ઇન્ડોનેશિયા", 95),
    (
        "Singapore",
        "सिंगापुर",
        "સિંગાપોર",
        "Singapore",
        "सिंगापुर",
        "સિંગાપોર",
        "Singapore",
        "सिंगापुर",
        "સિંગાપોર",
        94,
    ),
    ("Thailand", "थाईलैंड", "થાઇલેન્ડ", "Bangkok", "बैंकॉक", "બેંગકોક", "Thailand", "थाईलैंड", "થાઇલેન્ડ", 93),
    ("Munnar", "मुन्नार", "મુન્નાર", "Kerala", "केरल", "કેરળ", "India", "भारत", "ભારત", 85),
    ("Ooty", "ऊटी", "ઊટી", "Tamil Nadu", "तमिलनाडु", "તમિલનાડુ", "India", "भारत", "ભારત", 84),
    (
        "Kodaikanal",
        "कोडाइकनाल",
        "કોડાઈકેનાલ",
        "Tamil Nadu",
        "तमिलनाडु",
        "તમિલનાડુ",
        "India",
        "भारत",
        "ભારત",
        80,
    ),
    ("Coorg", "कूर्ग", "કૂર્ગ", "Karnataka", "कर्नाटक", "કર્ણાટક", "India", "भारत", "ભારત", 83),
    ("Mysore", "मैसूर", "મૈસૂર", "Karnataka", "कर्नाटक", "કર્ણાટક", "India", "भारत", "ભારત", 79),
    ("Hampi", "हम्पी", "હમ્પી", "Karnataka", "कर्नाटक", "કર્ણાટક", "India", "भारत", "ભારત", 77),
    (
        "Agra",
        "आगरा",
        "આગ્રા",
        "Uttar Pradesh",
        "उत्तर प्रदेश",
        "ઉત્તર પ્રદેશ",
        "India",
        "भारत",
        "ભારત",
        88,
    ),
    (
        "Varanasi",
        "वाराणसी",
        "વારાણસી",
        "Uttar Pradesh",
        "उत्तर प्रदेश",
        "ઉત્તર પ્રદેશ",
        "India",
        "भारत",
        "ભારત",
        87,
    ),
    ("Jodhpur", "जोधपुर", "જોધપુર", "Rajasthan", "राजस्थान", "રાજસ્થાન", "India", "भारत", "ભારત", 82),
    ("Jaisalmer", "जैसलमेर", "જેસલમેર", "Rajasthan", "राजस्थान", "રાજસ્થાન", "India", "भारत", "ભારત", 86),
    (
        "Mount Abu",
        "माउंट आबू",
        "માઉન્ટ આબુ",
        "Rajasthan",
        "राजस्थान",
        "રાજસ્થાન",
        "India",
        "भारत",
        "ભારત",
        78,
    ),
    (
        "Nainital",
        "नैनीताल",
        "નૈનીતાલ",
        "Uttarakhand",
        "उत्तराखंड",
        "ઉત્તરાખંડ",
        "India",
        "भारत",
        "ભારત",
        84,
    ),
    ("Mussoorie", "मसूरी", "મસૂરી", "Uttarakhand", "उत्तराखंड", "ઉત્તરાખંડ", "India", "भारत", "ભારત", 83),
    (
        "Haridwar",
        "हरिद्वार",
        "હરિદ્વાર",
        "Uttarakhand",
        "उत्तराखंड",
        "ઉત્તરાખંડ",
        "India",
        "भारत",
        "ભારત",
        81,
    ),
    ("Gangtok", "गंगटोक", "ગંગટોક", "Sikkim", "सिक्किम", "સિક્કિમ", "India", "भारत", "ભારત", 86),
    ("Shillong", "शिलांग", "શિલોંગ", "Meghalaya", "मेघालय", "મેઘાલય", "India", "भारत", "ભારત", 82),
    ("Kutch", "कच्छ", "કચ્છ", "Gujarat", "गुजरात", "ગુજરાત", "India", "भारत", "ભારત", 88),
    ("Dwarka", "द्वारका", "દ્વારકા", "Gujarat", "गुजरात", "ગુજરાત", "India", "भारत", "ભારત", 84),
    ("Somnath", "सोमनाथ", "સોમનાથ", "Gujarat", "गुजरात", "ગુજરાત", "India", "भारत", "ભારત", 82),
    ("Gir Forest", "गिर वन", "ગીર વન", "Gujarat", "गुजरात", "ગુજરાત", "India", "भारत", "ભારત", 85),
    ("Saputara", "सापुतारा", "સાપુતારા", "Gujarat", "गुजरात", "ગુજરાત", "India", "भारत", "ભારત", 74),
    (
        "Mahabaleshwar",
        "महाबलेश्वर",
        "મહાબળેશ્વર",
        "Maharashtra",
        "महाराष्ट्र",
        "મહારાષ્ટ્ર",
        "India",
        "भारत",
        "ભારત",
        80,
    ),
    (
        "Lonavala",
        "लोनावाला",
        "લોનાવાલા",
        "Maharashtra",
        "महाराष्ट्र",
        "મહારાષ્ટ્ર",
        "India",
        "भारत",
        "ભારત",
        76,
    ),
    ("Alleppey", "अलेप्पी", "અલેપ્પી", "Kerala", "केरल", "કેરળ", "India", "भारत", "ભારત", 87),
    ("Kovalam", "कोवलम", "કોવલમ", "Kerala", "केरल", "કેરળ", "India", "भारत", "ભારત", 75),
    (
        "Dharamshala",
        "धर्मशाला",
        "ધર્મશાલા",
        "Himachal Pradesh",
        "हिमाचल प्रदेश",
        "હિમાચલ પ્રદેશ",
        "India",
        "भारत",
        "ભારત",
        81,
    ),
    (
        "Spiti Valley",
        "स्पीति घाटी",
        "સ્પીતિ ખીણ",
        "Himachal Pradesh",
        "हिमाचल प्रदेश",
        "હિમાચલ પ્રદેશ",
        "India",
        "भारत",
        "ભારત",
        84,
    ),
    ("Kaziranga", "काजीरंगा", "કાઝીરંગા", "Assam", "असम", "આસામ", "India", "भारत", "ભારત", 73),
    ("Puri", "पुरी", "પુરી", "Odisha", "ओडिशा", "ઓડિશા", "India", "भारत", "ભારત", 76),
    ("Maldives", "मालदीव", "માલદીવ", "Male", "माले", "માલે", "Maldives", "मालदीव", "માલદીવ", 92),
    (
        "Sri Lanka",
        "श्रीलंका",
        "શ્રીલંકા",
        "Colombo",
        "कोलंबो",
        "કોલંબો",
        "Sri Lanka",
        "श्रीलंका",
        "શ્રીલંકા",
        81,
    ),
    ("Vietnam", "वियतनाम", "વિયેતનામ", "Hanoi", "हनोई", "હનોઈ", "Vietnam", "वियतनाम", "વિયેતનામ", 85),
    (
        "Malaysia",
        "मलेशिया",
        "મલેશિયા",
        "Kuala Lumpur",
        "कुआलालंपुर",
        "કુઆલાલંપુર",
        "Malaysia",
        "मलेशिया",
        "મલેશિયા",
        83,
    ),
    ("Nepal", "नेपाल", "નેપાળ", "Kathmandu", "काठमांडू", "કાઠમંડુ", "Nepal", "नेपाल", "નેપાળ", 80),
    ("Bhutan", "भूटान", "ભૂતાન", "Thimphu", "थिम्पू", "થિમ્પુ", "Bhutan", "भूटान", "ભૂતાન", 79),
]

PACKAGE_TEMPLATES: list[dict[str, str]] = [
    {
        "en_title": "{dest} Beach & Leisure Holiday",
        "hi_title": "{dest} समुद्र तट और विश्राम अवकाश",
        "gu_title": "{dest} બીચ અને આરામ રજા",
        "en_desc": "Enjoy guided sightseeing, relaxing stays, and local cuisine across {dest}.",
        "hi_desc": "{dest} में निर्देशित दर्शनीय स्थलों की यात्रा, आरामदायक ठहराव और स्थानीय व्यंजनों का आनंद लें।",
        "gu_desc": "{dest} માં માર્ગદર્શિત ફરવા, આરામદાયક રોકાણ અને સ્થાનિક ભોજનનો આનંદ માણો.",
    },
    {
        "en_title": "{dest} Adventure Group Trip",
        "hi_title": "{dest} एडवेंचर ग्रुप ट्रिप",
        "gu_title": "{dest} એડવેન્ચર ગ્રુપ ટ્રિપ",
        "en_desc": "An action-packed group tour in {dest} with outdoor excursions and scenic routes.",
        "hi_desc": "{dest} में बाहरी गतिविधियों और मनोरम रास्तों के साथ रोमांचक ग्रुप टूर।",
        "gu_desc": "{dest} માં આઉટડોર પ્રવૃત્તિઓ અને સુંદર રસ્તાઓ સાથે રોમાંચક ગ્રુપ ટૂર.",
    },
    {
        "en_title": "{dest} Heritage & Culture Tour",
        "hi_title": "{dest} विरासत और संस्कृति यात्रा",
        "gu_title": "{dest} વારસો અને સંસ્કૃતિ પ્રવાસ",
        "en_desc": "Explore historic landmarks, local markets, and traditions of {dest}.",
        "hi_desc": "{dest} के ऐतिहासिक स्थलों, स्थानीय बाजारों और परंपराओं को करीब से जानें।",
        "gu_desc": "{dest} ના ઐતિહાસિક સ્થળો, સ્થાનિક બજારો અને પરંપરાઓનો અનુભવ કરો.",
    },
    {
        "en_title": "{dest} Family Delight Escape",
        "hi_title": "{dest} फैमिली डिलाइट एस्केप",
        "gu_title": "{dest} ફેમિલી ડિલાઇટ એસ્કેપ",
        "en_desc": "A comfortable family-friendly group departure covering the highlights of {dest}.",
        "hi_desc": "{dest} के प्रमुख आकर्षणों को शामिल करते हुए आरामदायक पारिवारिक ग्रुप यात्रा।",
        "gu_desc": "{dest} ના મુખ્ય આકર્ષણોને આવરી લેતો આરામદાયક પારિવારિક ગ્રુપ પ્રવાસ.",
    },
    {
        "en_title": "{dest} Luxury Signature Vacation",
        "hi_title": "{dest} लक्ज़री सिग्नेचर वेकेशन",
        "gu_title": "{dest} લક્ઝરી સિગ્નેચર વેકેશન",
        "en_desc": "Premium hotels, curated experiences, and private transfers throughout {dest}.",
        "hi_desc": "{dest} में प्रीमियम होटल, विशेष अनुभव और निजी ट्रांसफ़र के साथ शाही अवकाश।",
        "gu_desc": "{dest} માં પ્રીમિયમ હોટલ, ખાસ અનુભવો અને ખાનગી ટ્રાન્સફર સાથે ભવ્ય રજા.",
    },
    {
        "en_title": "{dest} Backwater & Nature Retreat",
        "hi_title": "{dest} प्रकृति और विश्राम रिट्रीट",
        "gu_title": "{dest} પ્રકૃતિ અને શાંતિ રિટ્રીટ",
        "en_desc": "Unwind amid scenic landscapes and peaceful stays during your {dest} journey.",
        "hi_desc": "अपनी {dest} यात्रा के दौरान शांत वातावरण और प्राकृतिक सौंदर्य का अनुभव करें।",
        "gu_desc": "તમારી {dest} યાત્રા દરમિયાન શાંત વાતાવરણ અને કુદરતી સૌંદર્યનો આનંદ લો.",
    },
]


def seed_database(target_packages: int, seed: int, batch_size: int = 1000) -> None:
    rng = random.Random(seed)
    Faker.seed(seed)
    fake = Faker()

    start_time = time.perf_counter()
    db = SessionLocal()
    try:
        existing_dests = db.scalars(select(Destination).order_by(Destination.id.asc())).all()
        created_dests = 0

        if not existing_dests:
            dest_rows = []
            for d in DESTINATIONS:
                en_name, hi_name, gu_name, en_st, hi_st, gu_st, en_co, hi_co, gu_co, pop = d
                dest_rows.append(
                    {
                        "name": {"en": en_name, "hi": hi_name, "gu": gu_name},
                        "state": {"en": en_st, "hi": hi_st, "gu": gu_st},
                        "country": {"en": en_co, "hi": hi_co, "gu": gu_co},
                        "description": {
                            "en": f"Discover the beauty, culture, and unforgettable group tours in {en_name}.",
                            "hi": f"{hi_name} की सुंदरता, संस्कृति और अविस्मरणीय ग्रुप टूर की खोज करें।",
                            "gu": f"{gu_name} ની સુંદરતા, સંસ્કૃતિ અને અવિસ્મરણીય ગ્રુપ ટૂરનો અનુભવ કરો.",
                        },
                        "popularity_score": pop,
                        "is_active": True,
                    }
                )
            db.execute(insert(Destination), dest_rows)
            db.commit()
            created_dests = len(dest_rows)
            existing_dests = db.scalars(select(Destination).order_by(Destination.id.asc())).all()

        existing_pkg_count = int(db.scalar(select(func.count(TourPackage.id))) or 0)
        to_create = max(0, target_packages - existing_pkg_count)

        created_pkgs = 0
        today = date(2027, 1, 10)
        if to_create > 0:
            batch: list[dict[str, object]] = []
            for idx in range(existing_pkg_count + 1, existing_pkg_count + to_create + 1):
                dest = rng.choice(existing_dests)
                tmpl = rng.choice(PACKAGE_TEMPLATES)
                duration_days = rng.choice([3, 4, 5, 6, 7, 8, 10, 12])
                duration_nights = duration_days - 1
                dep_offset = rng.randint(1, 365)
                dep_date = today + timedelta(days=dep_offset)
                ret_date = dep_date + timedelta(days=duration_days)
                total_seats = rng.choice([15, 20, 24, 30, 35, 40, 45])
                available_seats = rng.randint(0, total_seats)
                base_price = Decimal(rng.randint(8, 145) * 1000) + Decimal(
                    rng.choice([0, 499, 999])
                )
                rating = Decimal(str(round(rng.uniform(3.2, 5.0), 2)))
                review_count = rng.randint(5, 850)
                is_featured = rng.random() < 0.12

                en_d = dest.name["en"]
                hi_d = dest.name["hi"]
                gu_d = dest.name["gu"]

                batch.append(
                    {
                        "package_code": f"TRV-{seed}-{idx:05d}",
                        "title": {
                            "en": f"{tmpl['en_title'].format(dest=en_d)} ({duration_days}D/{duration_nights}N)",
                            "hi": f"{tmpl['hi_title'].format(dest=hi_d)} ({duration_days} दिन/{duration_nights} रात)",
                            "gu": f"{tmpl['gu_title'].format(dest=gu_d)} ({duration_days} દિવસ/{duration_nights} રાત)",
                        },
                        "description": {
                            "en": f"{tmpl['en_desc'].format(dest=en_d)} Guided by {fake.first_name()}.",
                            "hi": tmpl["hi_desc"].format(dest=hi_d),
                            "gu": tmpl["gu_desc"].format(dest=gu_d),
                        },
                        "destination_id": dest.id,
                        "duration_days": duration_days,
                        "duration_nights": duration_nights,
                        "price": base_price,
                        "total_seats": total_seats,
                        "available_seats": available_seats,
                        "rating": rating,
                        "review_count": review_count,
                        "departure_date": dep_date,
                        "return_date": ret_date,
                        "is_featured": is_featured,
                        "is_active": True,
                    }
                )

                if len(batch) >= batch_size:
                    db.execute(insert(TourPackage), batch)
                    db.commit()
                    created_pkgs += len(batch)
                    batch.clear()

            if batch:
                db.execute(insert(TourPackage), batch)
                db.commit()
                created_pkgs += len(batch)

        final_dest_count = int(db.scalar(select(func.count(Destination.id))) or 0)
        final_pkg_count = int(db.scalar(select(func.count(TourPackage.id))) or 0)
        elapsed = time.perf_counter() - start_time

        print(f"Destinations created: {created_dests}")
        print(f"Packages created:     {created_pkgs}")
        print(f"Duration:             {elapsed:.2f}s")
        print(f"Final destinations:   {final_dest_count}")
        print(f"Final packages:       {final_pkg_count}")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed realistic multilingual travel data.")
    parser.add_argument("--packages", type=int, default=10000, help="Target total package count")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    args = parser.parse_args()
    seed_database(target_packages=args.packages, seed=args.seed)


if __name__ == "__main__":
    main()
