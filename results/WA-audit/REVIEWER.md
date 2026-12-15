# Reviewer instructions

You are reading product pages as a shopper in the US would see them. For each card in your batch file, write one row
in your CSV. Do not guess at anything the page does not show, and do not look anything up elsewhere.

1. Read the card's text. It starts near the product title. Find the product block: the title, the price beside it,
   the add-to-cart control. Ignore navigation, "you may also like", related products, reviews and footers.
2. Open the screenshot (the path on the card) when the text leaves the call open: which of two prices is current,
   whether a price is struck through, whether the cart button is greyed out, or whether the page is a wall or blank.
3. Fill the row:
   - `readable`: yes, or no when the page is blocked, a captcha or bot wall, an error, a region or age gate, empty,
     a collection or search page, or a different product from the title on the card.
   - `reason`: one or two words when not readable.
   - `price`: the amount a shopper pays for the product's default selection, as a number (19.99). Not a shipping,
     tax, coupon ("with code"), subscription, bundle, quantity-tier ("buy 3+"), per-unit ("/day", "each") or
     instalment ("4 payments of") amount. If the page shows a range and no selection, leave it blank and say so in note.
   - `reference_price`: the struck-through, "was", "regular price", "compare at" or "list price" amount for the same
     selection, as a number. Blank when the page shows none. A "save X%" badge without an amount is not a price.
   - `stock`: in when the selection can be added to cart; out when the page says sold out, out of stock, unavailable
     or the cart control is disabled for it; unclear otherwise (no cart control, pre-order wording, "contact us").
   - `note`: short, only for hard calls (two prices near the title, variant picker, banner prices).
4. Use plain numbers without "$" or commas. Keep notes free of commas or wrap them in double quotes.

Output: a CSV with the header `i,readable,reason,price,reference_price,stock,note`, where `i` is the page number on
the card (no leading zeros), one row per card, every card in the batch.
