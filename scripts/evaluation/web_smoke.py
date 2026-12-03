"""Exercise the running Vite UI and its real chat backend in a fresh Chrome session."""
import argparse
import json
from playwright.sync_api import sync_playwright

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://localhost:5173')
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.goto(args.url)
        page.get_by_role("button", name="숙소 추천받기", exact=True).click()
        previous = None
        for message in ["조용한 런던 호텔을 추천해 줘", "방금 첫 번째로 추천한 호텔은 빼줘"]:
            page.get_by_role("textbox", name="숙소 추천 메시지").fill(message)
            with page.expect_response(lambda r: r.url.endswith("/api/chat"), timeout=65000) as result:
                page.get_by_role("button", name="전송", exact=True).click()
            response = result.value
            data = response.json()
            if response.status != 200:
                raise RuntimeError((response.status, data.get("detail")))
            ids = [item["id"] for item in data["recommendations"]]
            assert 0 < len(ids) <= 3
            cards = page.locator(".msg-agent").filter(has=page.locator(".chat-pick")).last
            cards.locator(".pick-name").first.get_by_text(data["recommendations"][0]["name"], exact=True).wait_for()
            assert cards.locator(".pick-name").all_text_contents() == [h["name"] for h in data["recommendations"]]
            print(json.dumps(dict(message=message, hotel_ids=ids, preferences=data["preferences"]), ensure_ascii=False), flush=True)
            if previous:
                assert data["conversation_id"] == conversation and previous[0] not in ids
                assert all(pref in data["preferences"] for pref in preferences)
            previous, conversation, preferences = ids, data["conversation_id"], data["preferences"]
        browser.close()


if __name__ == '__main__':
    main()
