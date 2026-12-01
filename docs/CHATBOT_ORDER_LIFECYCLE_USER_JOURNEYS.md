# Chatbot User Journey — Cart, Checkout, Orders, Cancellation & Logout

## Purpose

This document records the end-to-end chatbot conversation used to validate the ecommerce cart/order lifecycle. It is maintained with Assistant-Service because it describes the chatbot's user-facing conversation contract across the Angular storefront, Assistant-Service, Cart/Order Service, and Product Service.

**Documentation home:** `Assistant-Service`  
**Feature branch:** `feature/complete-chatbot-order-lifecycle`  
**Scope:** Documentation only. No application code, database schema, migrations, or deployment configuration is changed by this document.

## Conversation conventions

- Send the user messages exactly as shown in the **User message** column.
- Compare the chatbot response with the expected behavior. IDs, hashes, totals, and product quantities are runtime values and will vary.
- A successful response must be followed by the relevant UI or service-level verification where noted.
- Never treat a checkout preview as an order. An order is created only after the explicit confirmation message.
- Never assume cancellation is complete until the chatbot confirms it and the Product Service reports stock restoration.

## 1. Guest browsing and access guards

| Step | User message | Expected chatbot response / behavior | Verification |
|---|---|---|---|
| 1.1 | `Show me products` | Lists available products, prices, variants, and stock where available. Example: **Gaming Laptop Pro — ₹75,000**, Silver variant with current stock. | Product list is visible in the Angular storefront. |
| 1.2 | `Add Gaming Laptop Pro to my cart` (while logged out) | **Observed:** `Please log in to add products to your cart.` No cart item is created. | Cart remains unchanged. |
| 1.3 | `Show my orders` (while logged out) | Must require authentication / ask the guest to log in; it must not expose another user's orders. | No order details are disclosed to the guest. |

## 2. Login and authenticated cart flow

After the user logs in through the storefront, continue the conversation.

| Step | User message | Expected chatbot response / behavior | Verification |
|---|---|---|---|
| 2.1 | `Add Gaming Laptop Pro to my cart` | **Observed:** `Added 1 × Gaming Laptop Pro (Silver) to your cart. Stock will be checked and deducted only during checkout.` | Angular cart shows Gaming Laptop Pro, Silver, variant ID 1, quantity 1, item price ₹75,000. Stock is not deducted at add-to-cart time. |
| 2.2 | `Show my cart` | Shows the cart item, variant, quantity, unit price, and subtotal. **Observed:** Gaming Laptop Pro (Silver) × 1 at ₹75,000. | Chatbot cart contents match the Angular cart. |
| 2.3 | `Show me products` | Lists products and current stock. | Before checkout, capture the selected variant's stock as the baseline for later comparison. |

## 3. Checkout preview — no order yet

| Step | User message | Expected chatbot response / behavior | Verification |
|---|---|---|---|
| 3.1 | `Checkout` | Displays a checkout summary, a checkout reference / checkout ID, a cart verification hash, and an exact confirmation instruction. It explicitly says no order is created until confirmation. | Confirm the product, variant, quantity, price, checkout ID, and cart hash. Do not treat this preview as a placed order. |
| 3.2 | Use the exact confirmation template returned by the chatbot, replacing the contact and address placeholders with valid user-provided values. | The confirmation must use the same checkout ID and cart hash from the preview. | Do not send placeholder text such as `Your full delivery address.`. |

Example confirmation format (use the values from the current preview, not these illustrative placeholders):

```text
CONFIRM CHECKOUT checkout_id: <checkout-id> cart_hash: <cart-hash> contact: <contact-number> address: <full-delivery-address>
```

### Checkout error handling

- **Observed historical failure:** `Checkout service could not place your order. Please try again later.`
- The associated server log identified a missing `orders.checkout_request_id` database column. The existing additive Alembic migration was subsequently applied and the column plus its unique constraint were verified.
- If checkout fails again, preserve the exact chatbot response and inspect Cart/Order Service logs and migration status before retrying.
- Do not claim an order was placed unless the chatbot returns a successful order confirmation and the order can be retrieved.

## 4. Explicit checkout confirmation and order placement

| Step | User message | Expected chatbot response / behavior | Verification |
|---|---|---|---|
| 4.1 | `CONFIRM CHECKOUT checkout_id: <checkout-id> cart_hash: <cart-hash> contact: <contact-number> address: <full-delivery-address>` | On success, returns an order number and confirms that the order was placed. **Observed:** `Your order #2031 has been placed successfully. Stock is deducted for the confirmed items.` | Run `Show my orders` and confirm the new order is listed with status `placed`. |
| 4.2 | `Show my orders` | Lists the authenticated user's recent orders, their order numbers, statuses, and totals. | Confirm the new order number appears. |
| 4.3 | `Show order 2031 details` (replace with the current order number) | **Observed for #2031:** order status `placed`, total ₹75,000, Product ID 1, Variant ID 1, Quantity 1, Price ₹75,000. | Verify order item, variant, quantity, and amount against the checkout preview. |

## 5. Cancellation confirmation and inventory restoration

Cancellation is a two-step confirmation flow. The first message only requests cancellation.

| Step | User message | Expected chatbot response / behavior | Verification |
|---|---|---|---|
| 5.1 | `Cancel order #<order-number>` | Asks for explicit confirmation, e.g. `Please confirm: do you want me to cancel order #2031? Reply exactly: CONFIRM CANCEL ORDER #2031. No cancellation has been submitted yet.` | At this point the order is not cancelled and stock must not yet be restored. |
| 5.2 | `CONFIRM CANCEL ORDER #<order-number>` | On success, confirms cancellation and Product Service stock restoration. **Observed:** `Order #2031 has been cancelled successfully. The Product Service confirmed that the ordered variant stock was restored.` | Check order status and then query the product list again. |
| 5.3 | `Show me products` | Lists the product and its updated variant stock. | Compare with the stock captured before checkout. For the observed Gaming Laptop Pro Silver test, stock changed from 5 before checkout, to 4 after order placement, and back to 5 after cancellation. |

### Cancellation safety expectations

- Cancellation must require the exact explicit confirmation phrase.
- Before confirmation, no cancellation or stock restoration should occur.
- A successful cancellation must not restore stock more than once, including when a confirmation is retried.
- The Cart/Order Service should only report success after Product Service confirms the stock restoration.
- If cancellation fails or stock does not return to the expected value, capture the chatbot response and service logs. Do not manually adjust stock as part of this chatbot test.

## 6. Logout and guest-state recheck

The logout UI action is performed in the Angular storefront, not by inventing a chatbot command.

| Step | User action / message | Expected behavior | Verification |
|---|---|---|---|
| 6.1 | Use the storefront's **Logout** action. | Session/token is cleared and the UI returns to its guest state. | Header shows the guest state; authenticated account details are no longer shown. |
| 6.2 | `Add Gaming Laptop Pro to my cart` | Expected guest guard: `Please log in to add products to your cart.` | No authenticated user's cart is modified. |
| 6.3 | `Show my orders` | Expected to require login and never return the previous user's orders. | No private order information is shown. |
| 6.4 | `Show me products` | Public product browsing remains available. | Product list can still be viewed as a guest. |

**Logout status:** The post-logout checks above are the expected regression test. Record the actual UI and chatbot responses when this sequence is run; do not mark it passed based only on the earlier login/cart/order test.

## 7. Observed end-to-end test evidence

The following lifecycle was completed successfully in the storefront and chatbot:

1. Guest product browsing succeeded.
2. Guest add-to-cart was blocked with a login prompt.
3. After login, Gaming Laptop Pro (Silver) was added to the cart.
4. The chatbot and Angular cart showed quantity 1 and item price ₹75,000.
5. Checkout preview generated a checkout ID and cart hash; no order was created at preview time.
6. After the database migration was applied and verified, explicit checkout confirmation created **Order #2031**.
7. Order listing and order detail lookup returned Order #2031 with status `placed`.
8. Explicit cancellation confirmation cancelled Order #2031.
9. The chatbot confirmed Product Service stock restoration.
10. Product listing showed Silver stock return from **4 to 5**, confirming the one-unit restoration.

## 8. Known discrepancy to track

During the observed test, the Angular cart showed:

- Item subtotal: ₹75,000
- Delivery charge: ₹100
- Angular cart total: ₹75,100

The chatbot cart, checkout preview, and placed order #2031 showed ₹75,000. The item price matched, but the ₹100 delivery charge was not included in the chatbot/order total.

**Follow-up:** Align the delivery-charge calculation and displayed total across Angular cart, chatbot cart, checkout preview, and persisted order. Retest before treating the totals as consistent.

## 9. Quick regression checklist

- [ ] Guest can browse products.
- [ ] Guest cannot add items to a cart.
- [ ] Guest cannot view authenticated order history.
- [ ] Login enables add-to-cart.
- [ ] Add-to-cart does not deduct stock.
- [ ] View-cart contents match the storefront.
- [ ] Checkout preview does not create an order.
- [ ] Invalid / failed checkout returns a clear error and does not create a duplicate order.
- [ ] Explicit checkout confirmation creates one order.
- [ ] Order list and order details show the new order.
- [ ] Cancellation request alone does not cancel the order.
- [ ] Explicit cancellation confirmation cancels the order.
- [ ] Product Service confirms stock restoration.
- [ ] Retried cancellation does not restore stock twice.
- [ ] Logout clears authenticated UI state.
- [ ] Post-logout cart/order requests are guarded.
- [ ] Product browsing remains available after logout.
- [ ] Delivery charge and total are consistent across all surfaces.
