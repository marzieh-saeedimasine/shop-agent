---
name: view-orders
description: Show and explain past orders. Use when the user asks what they ordered or how much they spent.
---

# View orders

1. Call `list_orders`. It returns the 20 most recent rows, newest first.
2. Each row is one unit. Group rows with the same product and time, and show the quantity.
3. Show the product, quantity, total and order ids. Times are in UTC.
4. If you add up spending, say that it covers only the orders shown.
