---
name: place-order
description: Order a product. Use when the user clearly wants to buy something.
---

# Place an order

1. Make sure you know exactly which product the user means. If several fit, ask.
2. Get the product id from a search in this chat. Never guess an id.
3. Use quantity 1 unless the user gives a number. The limit is 10 per order.
4. Call `place_order` once per product. The app shows the user a confirmation button, so
   do not ask for confirmation yourself.
5. When it returns order ids, tell the user the product, quantity, total and order ids.
6. If the user cancels, accept it and offer to look for something else. Do not retry.
