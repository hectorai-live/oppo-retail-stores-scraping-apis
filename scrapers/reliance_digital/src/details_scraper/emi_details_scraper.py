from config import config
from src.loader.curl_loader import fetch_json, parse_curl_file


def fetch_emi_options(article_id, slug):
    headers = parse_curl_file(config.EMI_CURL_FILE)
    url = config.EMI_URL_TEMPLATE.format(article_id=article_id, slug=slug)

    data = fetch_json(url, headers)

    price = data.get("best_plan", {}).get("transaction_amount", 0.0)

    options = []
    for card_entries in data.get("emi_data", {}).values():
        for plan in card_entries:
            options.append({
                "bank_name": plan.get("bank_name", ""),
                "card_name": plan.get("card_name", ""),
                "tenure": plan.get("tenure", 0),
                "interest_percentage": plan.get("interest_percentage", plan.get("interest", 0.0)),
                "emi_amount": plan.get("emi_amount", 0.0),
                "total_amount": plan.get("total_amount", 0.0),
                "interest_amount": plan.get("interest_amount", 0.0),
                "offer_amount": plan.get("offer_amount", 0.0),
                "total_offer_amount": plan.get("total_offer_amount"),
            })

    bank_offers = []
    for offer in data.get("bank_offers", []):
        bank_offers.append({"offer_desc": offer.get("offer_desc", "")})

    print(f"Fetched {len(options)} EMI options and {len(bank_offers)} bank offers for article_id={article_id}")
    return {"emi_options": options, "bank_offers": bank_offers, "price": price}
