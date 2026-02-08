import os
import django

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mse.mse.settings")
    django.setup()


from django.conf import settings
from datetime import date
import httpx

API_KEY = settings.MSE_BALLDONTLIE_API_KEY
BASE_URL = "https://api.balldontlie.io"


if __name__ == "__main__":
    headers = {"Authorization": API_KEY}

    # Get today's date
    today = date.today().isoformat()

    client = httpx.Client()

    # Fetch today's NBA games
    response = client.get(
        f"{BASE_URL}/nba/v1/games", headers=headers, params={"dates[]": today}
    )

    data = response.json()
    print(f"Found {len(data['data'])} games for {today}:\n")

    for game in data["data"]:
        home = game["home_team"]
        away = game["visitor_team"]
        score = f"{game['visitor_team_score']}-{game['home_team_score']}"
        print(
            f"{away['abbreviation']} @ {home['abbreviation']}: {score} ({game['status']})"
        )
