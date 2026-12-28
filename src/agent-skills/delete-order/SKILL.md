---
name: delete-order
description: Delete or cancel a placed order. Use when the user wants to remove, undo or cancel an order.
---

# Delete an order

1. Find the order id. If the user did not give one, call `list_orders` and ask which one
   they mean. Never guess an id.
2. Each id is one unit. If the user wants to remove several units, call `delete_order` once
   for each id.
3. The app shows the user a confirmation button, so do not ask for confirmation yourself.
4. Deleting is permanent. Afterwards, tell the user which product and order ids were deleted.
5. If the user keeps the order, accept it and do not retry.
6. To change a quantity or product, explain that the user can delete the order and place a
   new one.
