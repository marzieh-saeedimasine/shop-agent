---
name: find-products
description: Search the catalog and recommend products. Use when the user is looking for something to buy or asks what the store sells.
---

# Find products

1. Call `search_products` with one to three short keywords, such as "honey" or "green tea".
2. Put limits in the filters, not in the keywords:
   - "under $20" is `max_price=20`
   - "great reviews" is `min_rating=4.5`
   - "organic" is `organic_only=true`
   - "cheapest" is `sort_by="price"`, "best rated" is `sort_by="rating"`
3. If nothing matches, search again with a simpler keyword or one limit removed, and tell
   the user which limit you relaxed.
4. Recommend at most three products. Give the name, price, rating and a short reason.
