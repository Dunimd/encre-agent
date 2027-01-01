---
name: flyai
description: "FlyAI (飞猪旅行 / Fliggy) travel CLI: real-time keyword and AI travel search plus structured flight, train, hotel, attraction/POI, Marriott hotel and Marriott package search, returning JSON with prices, images and booking links."
aliases:
  - flyai
  - flyai-cli
  - fliggy
  - feizhu
  - travel-search
  - flight-search
  - hotel-search
when_to_use: "Search or compare flights, train tickets, hotels, attractions/POIs, Marriott hotels or hotel packages; find things to do, travel deals, tours, visas or local experiences; plan an itinerary or travel research with live FlyAI (Fliggy) results."
metadata:
  requires:
    bins:
      - flyai
  cliHelp: "flyai --help"
---

# FlyAI (飞猪旅行 / Fliggy Travel Search)

Use the `flyai` CLI through the `terminal` tool for live travel search. Every command prints one JSON object on `stdout`; errors and hints go to `stderr`. Use `flyai <command> --help` for exact flags of the installed version.

## Ground rules

- **Read-only search.** The CLI returns prices, details and booking links; it never books. Do not claim a booking was made.
- **Never expose credentials.** The host injects `FLYAI_API_KEY`; never echo it or put it in arguments or output.
- **Do not invent travel facts.** Quote returned names, prices, dates, durations and policies exactly; explicitly mark fields that are missing or unknown. If a command returns no results, say so and try a broader command or query.
- **Dates:** compute actual calendar dates for `YYYY-MM-DD` options from the current date; never guess relative dates.

## Choose the command

| Need | Command |
|---|---|
| Broad discovery: tickets, tours, packages, local experiences, hotels or flights in one query | `flyai keyword-search --query "..."` |
| Natural-language multi-constraint search or trip recommendation | `flyai ai-search --query "..."` |
| Compare flights | `flyai search-flight` |
| Compare trains | `flyai search-train` |
| Compare hotels | `flyai search-hotel` |
| Find attractions / POIs | `flyai search-poi` |
| Marriott hotel search | `flyai search-marriott-hotel` |
| Marriott hotel packages | `flyai search-marriott-package` |

Prefer `keyword-search` or `ai-search` when the user describes an open-ended trip or a non-hotel/non-flight product. Prefer structured commands when the user gives dates, airports/cities or filters and wants comparison.

## Keyword and AI search

```shell
flyai keyword-search --query "Hangzhou 3-day trip"
flyai keyword-search --query "Hong Kong SIM card"
flyai ai-search --query "五一去杭州玩三天，预算人均2000，想住西湖附近，推荐行程和酒店"
```

- `keyword-search` has alias `fliggy-fast-search`; `--query` is required. Results usually appear in `data.itemList[].info`, with fields such as `title`, `price`, `star`, `scoreDesc`, `tags`, `picUrl`, `jumpUrl`.
- `ai-search` has required `--query` for semantic/multi-constraint requests; `data` can be text or structured results.

## Structured searches

### Flights — `search-flight`

```shell
flyai search-flight --origin "北京" --destination "上海" --dep-date 2026-03-15
flyai search-flight --origin "上海" --destination "东京" --dep-date 2026-03-20 --back-date 2026-03-25 --journey-type 1
flyai search-flight --origin "北京" --destination "上海" --dep-date 2026-03-15 --sort-type 3
```

- Required: `--origin`. Usually also pass `--destination`, `--dep-date` (or `--dep-date-start`/`--dep-date-end`), and for round trips `--back-date` (or `--back-date-start`/`--back-date-end`).
- Filters: `--journey-type` (`1` direct, `2` transit), `--seat-class-name` (`economy`, `business`, `first`, comma-separated), `--transport-no`, `--transfer-city`, `--dep-hour-start`/`--dep-hour-end`, `--arr-hour-start`/`--arr-hour-end`, `--total-duration-hour`, `--max-price` (CNY).
- `--sort-type`: `1` price high→low, `2` recommended, `3` price low→high, `4` duration short→long, `5` duration long→short, `6` depart early→late, `7` depart late→early, `8` direct first.
- Results are in `data.itemList[]` with `adultPrice`, `totalDuration`, `jumpUrl`, and `journeys[].segments[]` (airports, terminals, times, flight number, cabin, duration).

### Trains — `search-train`

```shell
flyai search-train --origin "北京" --destination "上海" --dep-date 2026-03-15
flyai search-train --origin "北京" --destination "上海" --dep-date 2026-03-15 --max-price 800 --sort-type 3
```

- Accepts the same date, journey-type, hour-range, price, duration and sort options as `search-flight`.
- `--seat-class-name`: `second class`, `first class`, `business class`, `hard sleeper`, `soft sleeper` (comma-separated).
- Results are in `data.itemList[]` with `adultPrice`, `jumpUrl`, and `journeys[].segments[]` (stations, times, train number, seat class, duration).

### Hotels — `search-hotel` (alias `search-hotels`)

```shell
flyai search-hotel --dest-name "杭州" --poi-name "西湖" --check-in-date 2026-03-10 --check-out-date 2026-03-12
flyai search-hotel --dest-name "三亚" --hotel-stars "4,5" --sort rate_desc --max-price 800
```

- Required: `--dest-name` (country, province, city or district).
- Filters: `--key-words`, `--poi-name` (nearby attraction), `--hotel-types` (`酒店`, `民宿`, `客栈`), `--sort` (`distance_asc`, `rate_desc`, `price_asc`, `price_desc`, `no_rank`), `--check-in-date`/`--check-out-date` (`YYYY-MM-DD`), `--hotel-stars` (`1`-`5`, comma-separated), `--hotel-bed-types` (`大床房`, `双床房`, `多床房`, comma-separated), `--max-price` (CNY per night).
- Results are in `data.itemList[]`: `name`, `address`, `brandName`, `star`, `score`, `scoreDesc`, `price`, `mainPic`, `detailUrl`, `interestsPoi`, `review`.

### Attractions / POIs — `search-poi`

```shell
flyai search-poi --city-name "杭州" --keyword "西湖" --category "山湖田园"
flyai search-poi --city-name "北京" --poi-level 5
```

- Required: `--city-name`. Optional: `--poi-level` (`1`-`5`), `--keyword`, `--category` (single value).
- `--category` is validated by the CLI against **exact Chinese values**: `自然风光`, `山湖田园`, `森林丛林`, `峡谷瀑布`, `沙滩海岛`, `沙漠草原`, `人文古迹`, `古镇古村`, `历史古迹`, `园林花园`, `宗教场所`, `公园乐园`, `主题乐园`, `水上乐园`, `影视基地`, `动物园`, `植物园`, `海洋馆`, `体育场馆`, `演出赛事`, `剧院剧场`, `博物馆`, `纪念馆`, `展览馆`, `地标建筑`, `市集`, `文创街区`, `城市观光`, `户外活动`, `滑雪`, `漂流`, `冲浪`, `潜水`, `露营`, `温泉`.
- Results are in `data.itemList[]`: `name`, `address`, `id`, `mainPic`, `jumpUrl`, `freePoiStatus`, `ticketInfo` (`ticketName`, `price`, `priceDate`).

### Marriott hotels — `search-marriott-hotel`

```shell
flyai search-marriott-hotel --dest-name "上海" --key-words "万豪" --check-in-date 2026-03-20 --check-out-date 2026-03-22
flyai search-marriott-hotel --dest-name "杭州" --key-words "JW万豪" --sort price_asc --max-price 1200
```

- Required: `--dest-name`. Optional: `--key-words` (hotel name or brand), `--poi-name`, `--hotel-bed-types` (`大床房`, `双床房`, `多床房`), `--max-price`, `--sort` (`distance_asc`, `rate_desc`, `price_asc`, `price_desc`, `no_rank`), `--check-in-date`/`--check-out-date`.
- Results follow the hotel result shape with `mainPic` and `detailUrl`.

### Marriott packages — `search-marriott-package`

```shell
flyai search-marriott-package --keyword "上海"
flyai search-marriott-package --hotel-name "JW万豪" --sort-type price_asc
flyai search-marriott-package --province-or-city "海南" --sort-type price_desc
```

- Pass at least one dimension: `--keyword`, `--hotel-name`, or `--province-or-city`. Use one dimension at a time when possible.
- Optional: `--sort-type` (`price_asc`, `price_desc`).
- Results are in `data.itemList[]`: `name`, `brandName`, `hotelName`, `cityName`, `price`, `mainPic`, `detailUrl`, `sellingPoint`.

## Presenting results

- Parse the JSON and give a short ranked recommendation first, then a compact comparison table (name, price, rating, location/date, key constraint). Do not dump raw JSON unless asked.
- If an item has an image URL, show it on its own line **before** its booking link: `![]({picUrl})` (hotels and Marriott hotels use `mainPic`). If it has a booking URL, show `[Click to book]({url})` on its own line: `search-hotel`/`search-marriott-hotel` use `detailUrl`; `keyword-search`, `search-flight`, `search-train`, `search-poi` and Marriott packages use `jumpUrl`.
- If the response contains `systemMessage`, include that platform hint at the **end** of the answer.
- Mention naturally that results are based on FlyAI live results, and keep ticket/visa/refund rules as stated in the returned data.
