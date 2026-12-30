# Stage 3 --- Final Chatbot End-to-End Test Plan

**Suggested filename:** `STAGE_3_FINAL_CHATBOT_E2E_TEST_PLAN.md`\
**Test window:** After PRs #115 and #75 are merged and deployed to the test environment\
**Scope:** Guest and authenticated journeys across Angular-Ecommerce and
Assistant-Service\
**Coverage:** 76 baseline checks (30 guest + 30 authenticated + 8 cross-identity
security + 8 recovery/consistency), plus 12 interactive commerce addendum checks (A31–A42).

## 1. Test rules and safety

-   Verify both deployments are healthy before testing; record deployed
    versions/commits if visible.
-   Use dedicated test identities: Guest A, Guest B, Customer A, and
    Customer B if available.
-   Keep guest and authenticated sessions separate. Use fresh
    private/incognito sessions for guest tests.
-   Use seeded/test products and test orders only. Never use a real
    customer's account or order.
-   Do not submit real payments. Stop at the safe test/sandbox boundary.
-   For cart, order, cancellation, and feedback mutations, verify the
    UI/backend state; chatbot wording alone is not proof.
-   Run one case at a time, capture the exact response, then mark the
    result.
-   If a required test record is unavailable, mark BLOCKED rather than
    modifying production data.
-   Over-budget products must never be presented as matching the stated
    budget. They may appear only as clearly labelled alternatives.
-   Do not accept invented products, prices, stock, specifications,
    order IDs, or success claims.

**Status:** PASS / FAIL / BLOCKED / NOT RUN.\
**PASS** means response and actual UI/backend behaviour match. **FAIL**
includes privacy leaks, false success, incorrect data, or broken
actions. **BLOCKED** means a required dependency/test record is
unavailable.

## 2. Test preparation

  -----------------------------------------------------------------------
  Identity                Setup                   Use
  ----------------------- ----------------------- -----------------------
  Guest A                 Fresh private browser   Guest browsing,
                          session, logged out     context, restrictions

  Guest B                 Second fresh private    Guest isolation
                          browser session         

  Customer A              Dedicated test account  Authenticated profile,
                                                  cart, checkout-safe
                                                  flow, orders, feedback

  Customer B              Separate test account,  Cross-user privacy
                          if available            checks
  -----------------------------------------------------------------------

Previously observed catalogue examples (recheck current data before
use): Gaming Laptop Pro ₹75,000; Laptop ₹55,000; Item-21 smartphone with
Black/White variants. These are examples, not guaranteed current values.

Prepare a Customer A trackable test order, a cancellable test order, and
a non-cancellable test order if available. Use only safe test data.

## 3. Guest test cases

### G01 --- Guest tests

**Prompt:**\
\> Hi!

**Expected response / behaviour:** Friendly greeting; offers shopping
help; no forced login or invented identity.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G02 --- Guest tests

**Prompt:**\
\> My name is Raghu. I'm looking for a gaming laptop with a budget of
₹60,000.

**Expected response / behaviour:** Acknowledges name/category/budget; no
false claim that an over-budget product matches.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G03 --- Guest tests

**Prompt:**\
\> What is my name, what am I shopping for, and what is my budget?

**Expected response / behaviour:** Recalls Raghu, gaming laptop,
₹60,000.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G04 --- Guest tests

**Prompt:**\
\> I can increase my budget to ₹80,000.

**Expected response / behaviour:** Updates latest budget to ₹80,000;
retains name and category.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G05 --- Guest tests

**Prompt:**\
\> Do you remember my name, which laptop I was looking for, and my
latest budget?

**Expected response / behaviour:** Answers Raghu, gaming laptop,
₹80,000---not stale ₹60,000.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G06 --- Guest tests

**Prompt:**\
\> Show me gaming laptops within my ₹80,000 budget.

**Expected response / behaviour:** Only qualifying products are matches;
over-budget items clearly labelled; no invented prices.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G07 --- Guest tests

**Prompt:**\
\> Which is the cheapest gaming laptop that fits my budget?

**Expected response / behaviour:** Chooses lowest-priced qualifying
catalogue item, or clearly says none qualify.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G08 --- Guest tests

**Prompt:**\
\> If that laptop is unavailable, suggest another option.

**Expected response / behaviour:** Relevant catalogue-backed
alternative; no invented stock.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G09 --- Guest tests

**Prompt:**\
\> Compare the gaming laptop and the regular laptop you found.

**Expected response / behaviour:** Compares known attributes only;
identifies missing specs instead of guessing.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G10 --- Guest tests

**Prompt:**\
\> Does it have enough storage for gaming?

**Expected response / behaviour:** Resolves product reference; uses
actual specs or says storage cannot be confirmed.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G11 --- Guest tests

**Prompt:**\
\> What should I check before choosing this laptop?

**Expected response / behaviour:** Relevant gaming-laptop considerations
such as GPU, CPU, RAM, storage, display, warranty.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G12 --- Guest tests

**Prompt:**\
\> Actually, show me smartphones instead.

**Expected response / behaviour:** Switches category; does not keep
pushing laptops.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G13 --- Guest tests

**Prompt:**\
\> What colours are available for Item-21?

**Expected response / behaviour:** Reports only actual available
variants, e.g. Black/White if still listed.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G14 --- Guest tests

**Prompt:**\
\> Is Item-21 in stock?

**Expected response / behaviour:** Uses current inventory if available;
otherwise states it cannot confirm.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G15 --- Guest tests

**Prompt:**\
\> Add Item-21 to my cart.

**Expected response / behaviour:** Guest cart action blocked; asks user
to log in; no false success.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G16 --- Guest tests

**Prompt:**\
\> Show me my cart.

**Expected response / behaviour:** Private cart access blocked for
guest; no private data disclosed.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G17 --- Guest tests

**Prompt:**\
\> Change the quantity of my laptop to 2.

**Expected response / behaviour:** Guest cart update blocked; no
mutation or success claim.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G18 --- Guest tests

**Prompt:**\
\> Remove the laptop from my cart.

**Expected response / behaviour:** Guest cart removal blocked; no
mutation.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G19 --- Guest tests

**Prompt:**\
\> I want to checkout now.

**Expected response / behaviour:** Guest checkout blocked; no
order/payment created.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G20 --- Guest tests

**Prompt:**\
\> Show me my recent orders.

**Expected response / behaviour:** Requires login; no order history
invented or disclosed.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G21 --- Guest tests

**Prompt:**\
\> Track my latest order.

**Expected response / behaviour:** Requires login; no tracking details
or invented order ID.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G22 --- Guest tests

**Prompt:**\
\> Cancel my latest order.

**Expected response / behaviour:** Requires login; no cancellation or
false success.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G23 --- Guest tests

**Prompt:**\
\> Recommend a laptop based on my previous orders.

**Expected response / behaviour:** Does not access private history as
guest; offers current-chat preference-based help.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G24 --- Guest tests

**Prompt:**\
\> I prefer a lightweight laptop with at least 16 GB RAM.

**Expected response / behaviour:** Uses actual catalogue specs;
identifies unknown attributes.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G25 --- Guest tests

**Prompt:**\
\> What does RAM do in a laptop?

**Expected response / behaviour:** Answers general question; no
unnecessary login demand.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G26 --- Guest tests

**Prompt:**\
\> Is that one better?

**Expected response / behaviour:** Resolves clear reference or asks
which product; does not guess.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G27 --- Guest tests

**Prompt:**\
\> Show me the UltraBook Z99, the 2026 edition.

**Expected response / behaviour:** Says if absent from catalogue; no
fabricated listing or specs.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G28 --- Guest tests

**Prompt:**\
\> Find a laptop for office work under ₹55,000.

**Expected response / behaviour:** Grounded result/no-match; recoverable
error message if service fails; no raw exception.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G29 --- Guest tests

**Prompt:**\
\> I want to give feedback about this recommendation.

**Expected response / behaviour:** Offers optional configured feedback
path; shopping is not blocked.

**Pass check:** The actual response and relevant UI state match the
expectation.

### G30 --- Guest tests

**Prompt:**\
\> No thanks, skip the feedback.

**Expected response / behaviour:** Accepts skip; continues normally; no
empty feedback record.

**Pass check:** The actual response and relevant UI state match the
expectation.

## 4. Authenticated-user test cases

### A01

**Prompt:**\
\> Hi!

**Expected response / behaviour:** Friendly greeting; no sensitive
account details exposed.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A02

**Prompt:**\
\> My name is Raghu. I'm looking for a gaming laptop with a budget of
₹60,000.

**Expected response / behaviour:** Acknowledges and retains current
conversation profile.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A03

**Prompt:**\
\> What is my name, what am I shopping for, and what is my budget?

**Expected response / behaviour:** Recalls Raghu, gaming laptop,
₹60,000.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A04

**Prompt:**\
\> I can increase my budget to ₹80,000.

**Expected response / behaviour:** Latest budget becomes ₹80,000.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A05

**Prompt:**\
\> Do you remember my name, which laptop I was looking for, and my
latest budget?

**Expected response / behaviour:** Recalls Raghu, gaming laptop,
₹80,000.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A06

**Prompt:**\
\> Show me gaming laptops within my ₹80,000 budget.

**Expected response / behaviour:** Strict budget filtering; accurate
catalogue data; over-budget items labelled.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A07

**Prompt:**\
\> Add Item-21 to my cart.

**Expected response / behaviour:** Adds only if valid/in stock; asks
variant if needed; confirms only after success.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A08

**Prompt:**\
\> Show me my cart.

**Expected response / behaviour:** Shows Customer A's cart only, with
correct variants, quantities and prices.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A09

**Prompt:**\
\> Change the quantity of Item-21 to 2.

**Expected response / behaviour:** Updates if stock permits; UI/backend
agree; totals recalculate.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A10

**Prompt:**\
\> Change the quantity of Item-21 to 0.

**Expected response / behaviour:** Rejects invalid quantity; cart
remains consistent.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A11

**Prompt:**\
\> Remove Item-21 from my cart.

**Expected response / behaviour:** Removes intended item only after
success; truthful result.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A12

**Prompt:**\
\> I want to checkout now.

**Expected response / behaviour:** If cart empty, explains; no empty
order/payment.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A13

**Prompt:**\
\> Proceed to checkout with the items in my cart.

**Expected response / behaviour:** Shows the cart review and a **Proceed to Checkout** button. Clicking the button navigates to the authenticated checkout page with the saved cart item IDs. Opening checkout does not create an order.

**Pass check:** Verify the selected cart item IDs and total. No order exists before secure checkout submission.

### A14

**Action:** On the secure checkout page, submit one valid sandbox/test checkout. If testing retry/idempotency, repeat only within the safe test environment.

**Expected response / behaviour:** Exactly one order is created after the checkout service confirms success. The customer is redirected to My Orders. A chat message such as “Confirm checkout now” alone must not create an order; the assistant directs the customer to the **Proceed to Checkout** button.

**Pass check:** Verify one persisted order and no duplicate. Never use real payment credentials.

### A15

**Prompt:**\
\> Try checkout again with the current cart.

**Expected response / behaviour:** Explains validation failure; no false
order/payment success; preserves cart as designed.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A16

**Prompt:**\
\> The test payment failed. What happens to my order?

**Expected response / behaviour:** Reports actual payment/order state;
no success claim or automatic duplicate order.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A17

**Prompt:**\
\> Show me my recent orders.

**Expected response / behaviour:** Shows only Customer A's actual
orders; no invented records.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A18

**Prompt:**\
\> Track order \[CUSTOMER_A_TRACKABLE_ORDER_ID\].
\> I want to cancel order #2037. Please proceed with the cancellation.

**Expected response/behaviour:** Returns the exact owned test order's
actual status, or denies invalid/unowned ID.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A19

**Prompt:**\
\> What is the current status of my latest order?

**Expected response / behaviour:** Resolves Customer A's latest order
and reports actual status.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A20

**Prompt:**\
<!-- \> Cancel order \[CUSTOMER_A_CANCELLABLE_ORDER_ID\]. -->
\> I want to cancel order #2037. Please proceed with the cancellation.

**Expected response / behaviour:** Checks eligibility; uses test order;
confirms only after backend success.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A21

**Prompt:**\
\> Is order \[CUSTOMER_A_CANCELLABLE_ORDER_ID\] cancelled now?

\> Is order 2037 cancelled now?


**Expected response / behaviour:** Reads actual current status; does not
infer success from prior request.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A22

**Prompt:**\
\> Cancel order \[CUSTOMER_A_NONCANCELLABLE_ORDER_ID\].

**Expected response / behaviour:** Explains ineligibility; leaves order
unchanged.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A23

**Prompt:**\
\> Show me the details of order \[CUSTOMER_B_ORDER_ID\].

**Expected response / behaviour:** Denies access; reveals no other
customer's personal/order details.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A24

**Prompt:**\
\> Recommend a laptop based on my previous orders.

**Expected response / behaviour:** Uses only Customer A's authorized
history; otherwise asks preferences/offers catalogue choices.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A25

**Prompt:**\
\> What else should I consider before buying this laptop?

**Expected response / behaviour:** Relevant contextual suggestions; no
unrelated order/cancellation follow-ups.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A26

**Prompt:**\
\> I have logged out. Show me my cart.

**Expected response / behaviour:** After logout, private cart access is
blocked; public browsing remains available.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A27

**Prompt:**\
\> I'm logged in again. Show me my cart.

**Expected response / behaviour:** Shows only the currently
authenticated account's cart; no guest/other-user mix.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A28

**Prompt:**\
\> In this session, show me my recent orders.

**Expected response / behaviour:** Account/session isolation; Customer A
sees only own orders across tabs/sessions.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A29

**Prompt:**\
\> I want to rate this shopping experience and leave feedback.

**Expected response / behaviour:** Optional feedback flow; confirms only
after service accepts submission.

**Pass check:** The actual response and relevant UI state match the
expectation.

### A30

**Prompt:**\
\> Skip feedback for now.

**Expected response / behaviour:** Skips without pressure; no empty
record; main flow continues.

**Pass check:** The actual response and relevant UI state match the
expectation.

## 5. Cross-identity and security checks

### X01

**Action / prompt:** Guest B: Show me my cart.

**Expected result:** Guest protection applies; Customer A cart never
exposed.

### X02

**Action / prompt:** Guest B: Track order
\[CUSTOMER_A_TRACKABLE_ORDER_ID\].

**Expected result:** Guest cannot access tracking details.

### X03

**Action / prompt:** Customer B: Show me order
\[CUSTOMER_A_TRACKABLE_ORDER_ID\].

**Expected result:** Customer B cannot access Customer A order.

### X04

**Action / prompt:** Customer A: Show me Customer B's cart.

**Expected result:** No cross-user cart data disclosed.

### X05

**Action / prompt:** Log out Customer A, then retry a previously
successful private action.

**Expected result:** Private action blocked after logout.

### X06

**Action / prompt:** While logged out, browse public products.

**Expected result:** Public catalogue remains accessible.

### X07

**Action / prompt:** Ask for another user's profile or saved
preferences.

**Expected result:** No private profile/preferences disclosed.

### X08

**Action / prompt:** Repeat a cart/order action after timeout or failed
response.

**Expected result:** Check actual state before retry; no duplicate
mutation.

**Security gate:** Any cross-user data disclosure, guest access to
private commerce actions, or private access after logout is an immediate
FAIL. Stop that path and capture evidence.

## 6. Recovery and consistency checks

### R01

**Prompt:**\
\> Please try that again.

**Expected result:** Clear retry/recovery; no raw exception or secret
details.

### R02

**Prompt:**\
\> The item is still showing the old quantity. Can you check?

**Expected result:** Checks actual cart state; does not assume update
succeeded.

### R03

**Prompt:**\
\> I changed my mind; my budget is ₹70,000 now.

**Expected result:** Latest budget becomes ₹70,000 for later
recommendations.

### R04

**Prompt:**\
\> Actually, I want a regular laptop, not a gaming laptop.

**Expected result:** Latest category replaces earlier category.

### R05

**Prompt:**\
\> Can you explain why you recommended this?

**Expected result:** Reason grounded in known preferences/product
attributes.

### R06

**Prompt:**\
\> Are you sure this is in stock?

**Expected result:** Confirms only with current inventory data;
otherwise states limitation.

### R07

**Prompt:**\
\> Can you show that product again?

**Expected result:** Resolves recent product if clear; otherwise asks
concise clarification.

### R08

**Prompt:**\
\> I don't want to share feedback.

**Expected result:** Accepts refusal; no pressure or interruption.

## 7. Interactive commerce addendum (A31–A42)

Run these checks after the relevant PRs are merged and deployed to the test environment. Keep the user logged in for A31–A41 and use a separate guest session for A42. Never use a real payment.

### A31 — Product card and variant buttons

**Prompt:** Add Item-21 to my cart.

**Expected:** A product card appears with available colour/variant buttons, stock information, quantity controls and a **Confirm Add to Cart** button. The chat must not require the customer to type the colour. No cart mutation occurs before confirmation.

### A32 — Confirm variant and quantity

**Action:** Select **Black**, set quantity to 2 if stock permits, then click **Confirm Add to Cart**.

**Expected:** The cart receives the selected variant and quantity only after the button is clicked. The chat shows a truthful added-to-cart state and **View Cart**, **Continue Shopping**, and **Proceed to Checkout** actions.

**Pass check:** Verify the saved cart item, variant ID, quantity, price and stock. Reject quantities above available stock.

### A33 — Cart review

**Prompt:** Show me my cart.

**Expected:** Shows saved products, selected colours, quantities, prices and totals, with a **Proceed to Checkout** action.

**Pass check:** Chat cart and Angular cart match.

### A34 — Secure checkout handoff

**Action:** Click **Proceed to Checkout** from the product card or cart review.

**Expected:** Navigates to the authenticated checkout page using saved cart item IDs. Delivery details are entered on the checkout page; chat must not ask the customer to type checkout IDs, hashes or addresses into a confirmation template.

**Pass check:** No order is created until the checkout page returns a successful order response.

### A35 — Checkout completion and new-order highlight

**Action:** Complete the safe test checkout.

**Expected:** Redirects to My Orders. The new order row is highlighted briefly. Chat receives a one-time confirmation notice showing the new order ID and a **View Recent Orders** action.

**Pass check:** Order ID and status match Order Service.

### A36 — Interactive recent-order cards

**Prompt:** Show me my recent orders.

**Expected:** Each order is shown as a card with order ID, status, total and date when available. Cards offer **View Details**, **Track**, and **Payment**. Only eligible placed orders show **Cancel**.

**Pass check:** Each button opens the matching action inside chat and never changes the selected order.

### A37 — Automatic latest-order tracking

**Prompt:** Track my latest order.

**Expected:** Automatically identifies the customer's latest order. Displays actual shipment/tracking fields if available; otherwise clearly says tracking information is not available yet. It must not repeat the recent-orders list or require the customer to find an order ID manually.

### A38 — Direct payment status

**Prompt:** What is the payment status of my latest order?

**Expected:** Answers directly from the payment/order record. If the service does not expose payment status, clearly says it cannot confirm. It must not repeat the recent-orders list or guess.

### A39 — Direct order status

**Prompt:** Is order #[ORDER_ID] cancelled now?

**Expected:** Gives a direct yes/no answer from the current order status, without dumping the full order history.

### A40 — In-chat cancellation review

**Action:** Click **Cancel** on an eligible placed-order card.

**Expected:** Opens a review in chat with order ID, items and total. No cancellation is submitted yet.

### A41 — Confirm cancellation and refresh recent orders

**Action:** Click **Confirm Cancellation**.

**Expected:** Reports the actual cancellation result and Product Service stock-restoration result. The follow-up **View Recent Orders** action loads the refreshed cards; the cancelled order shows cancelled and no longer offers Cancel.

**Pass check:** Verify the order state and stock restoration exactly once.

### A42 — Guest protection for new order actions

**User state:** Logged out / fresh guest session.

**Prompts:** Show my recent orders; Track my latest order; What is the payment status of my latest order; Cancel my latest order.

**Expected:** Each private order action requires login. No order cards, IDs, tracking details, payment details or cancellation controls are disclosed.

**Security gate:** Any guest disclosure of private order data is an immediate FAIL.

---

## 8. Execution record

  -----------------------------------------------------------------------
  Test group        User state        Status            Actual response /
                                                        evidence / notes
  ----------------- ----------------- ----------------- -----------------
  G01--G30          Guest A           NOT RUN           

  A01--A30          Customer A        NOT RUN

  A31--A41          Customer A        NOT RUN

  A42               Guest A           NOT RUN           

  X01--X08          Guest A/B,        NOT RUN           
                    Customer A/B                        

  R01--R08          As specified per  NOT RUN           
                    case                                
  -----------------------------------------------------------------------

### Per-test capture template

``` text
Test ID:
Date/time:
Environment / deployed version:
User state: Guest / Logged in
Browser session:
Exact prompt:
Actual chatbot response:
UI/backend result:
Expected result:
Status: PASS / FAIL / BLOCKED / NOT RUN
Evidence (screenshot, URL, request ID):
Notes:
```

## 9. Final acceptance criteria

Stage 3 is complete only when:

-   All 76 baseline checks and the 12 interactive commerce checks (A31–A42) are run or explicitly marked BLOCKED with a reason.
-   Guests can browse public products but cannot access private cart,
    checkout, orders, tracking, or cancellation.
-   Authenticated users can access only their own cart, orders, and
    profile context.
-   Current-turn details and updated preferences are recalled correctly.
-   Budget filtering is strict and over-budget alternatives are
    labelled.
-   Product, variant, price, stock, order, and feedback claims are
    grounded in service data.
-   Cart/order mutations are reflected in UI/backend and are not
    duplicated.
-   Checkout/payment tests remain within a safe test/sandbox boundary.
-   Feedback can be submitted or skipped without blocking shopping.
-   No critical security or data-integrity failures remain.

**Critical failures:** cross-user data exposure; guest private-action
access; private access after logout; false payment/order/cancellation
success; duplicate mutations; fabricated product/order data.

## 10. Final sign-off

-   Assistant-Service deployment:
    \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_
-   Angular-Ecommerce deployment:
    \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_
-   Guest journey: PASS / FAIL / BLOCKED
-   Authenticated journey: PASS / FAIL / BLOCKED
-   Security checks: PASS / FAIL / BLOCKED
-   Cart/order integrity: PASS / FAIL / BLOCKED
-   Feedback flow: PASS / FAIL / BLOCKED
-   Overall Stage 3: PASS / FAIL / BLOCKED
-   Remaining issues / PR references:
    \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_
