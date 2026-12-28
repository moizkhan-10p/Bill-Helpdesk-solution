# 6. The helpdesk app

## 6.1 Who uses it

A helpdesk worker with a queue of customers. For each bill they need to see quickly: can I trust these figures, what is the answer, and what do I send? The screen puts the bill image beside the figures so staff can compare them.

## 6.2 Screen

```
+----------------------------------------------------------------------------------+
|  Bill helpdesk                                              [ Add bills ]         |
+----------------+--------------------------------+--------------------------------+
| Status [All v] |                                | K-Electric, April 2026   Ready |
| Provider [All] |                                | +-+-+-+-+ +-+-+                |
| Sort [Due v]   |                                | |3|4|3|0|.|0|0|  PKR to pay    |
|----------------|         bill image             | +-+-+-+-+ +-+-+  by 21 Apr 2026 |
| KE  Apr 2026   |                                | After due date: 3,716          |
| 3,430          |   (values clicked on the       |--------------------------------|
| due 21 Apr     |    right are outlined here)    | Questions | Bill check |        |
| Ready          |                                | Details | Usage                |
|----------------|                                |--------------------------------|
| LESCO Aug 2026 |                                | Customer's question            |
| 44,912         | [Fit] [Zoom in]                | [___________________] [Answer] |
| Ready          | [ ] Show what is sent to       | Answer ...                     |
|                |     the model                  | [Draft reply]                  |
+----------------+--------------------------------+--------------------------------+
```

- **Cases (left).** Provider, bill month, amount payable, due date, status. While a bill is being read, the row says "Reading…". A failed bill shows its error and a **Read again** button. Each case can be deleted after a confirmation.
- **Bill (centre).** Zoom and scroll. A switch shows the covered image that is sent to the model.
- **Summary (right, always visible).** Provider, month, status with its reasons, amount payable, due date, highest late amount.
- **Questions.** A box for the customer's question, the 12 standard questions as suggestions, the answer (marked "Estimate" when it is one), then **Draft reply**: an editable text box, **Copy**, and **Translate to Urdu**.
- **Bill check.** Four rows: check, result, numbers compared, note.
- **Details.** All Level 1 fields: dates, readings, amounts, and tables of charges and taxes with their printed labels. A null shows as "Not on the bill". Clicking a value outlines where it is printed. Values the readers disagreed on are marked "Check this value".
- **Usage.** Bar chart of the printed months, this month in black. Mark a month as unusual when it is further from the median than 2 × 1.4826 × the median absolute deviation. Skip that test on net-metered bills. A table gives units, bill and payment.

On screens under 1,100 pixels, stack the columns: cases, summary, tabs, image.

## 6.3 Look

One distinctive idea: **the amount payable is shown like the number wheels on an electricity meter**, white digits in black cells with the paisa in red. Everything else stays plain.

| Use | Value |
|---|---|
| Page | `#E4E9EA` cool grey, like a meter housing |
| Panels | `#FFFFFF`, thin lines `#C5CFD1` |
| Text | `#16262B`, secondary `#4C5F66` |
| Buttons and links | `#0B5C78` |
| Match, Ready | `#1E6B43` |
| Needs review, Can't check | `#8A5000` on `#FFF1D6` |
| Doesn't match, errors | `#B3261E` |
| Headings and figures | Bahnschrift, then "DIN Alternate", "Roboto Condensed", sans-serif |
| Body | "Segoe UI", system-ui, sans-serif |
| Urdu | "Noto Nastaliq Urdu", "Urdu Typesetting", serif, with `dir="rtl"` and `lang="ur"` |

No fonts or scripts from the internet. Status is always written in words, not only colour. Every control works with the keyboard and shows focus. Respect reduced motion.

## 6.4 Bill check and status

Follow section 1.4 of the requirements. Extra detail:

- Compare the Level 1 values, not the wider record, so staff see exactly what goes into the CSV.
- Name what is missing for `Can't check`: "The bill prints 4 separate meter registers, not one previous and one current reading", or "The bill prints one combined tax amount (498) with no breakdown".
- When the Charges difference equals a fuel adjustment printed outside the subtotal, say so: "Differs by 267, which is the fuel adjustment (FPA). This bill prints it outside the charges subtotal. Please confirm against the image."
- Other mismatches: "Differs by X. Please review: a value may have been misread, or a line may be printed elsewhere on the bill."
- Unsettled readings are shown as a separate notice. They don't change the status, because the rule for status is fixed.

## 6.5 API

JSON, on `127.0.0.1`. Errors return `{"error": "message for staff"}` with a 4xx or 5xx status.

| Request | Returns |
|---|---|
| `GET /` | The page |
| `GET /api/cases` | List: id, file name, state (`reading`, `done`, `failed`), error, provider, bill month, payable, due date, status |
| `POST /api/cases` (form field `bills`, many files) | New case ids, plus an error per rejected file. Reading runs in the background. |
| `GET /api/cases/<id>` | Level 1 object, labelled charge and tax lines, checks, status, reasons, history with unusual flags, disagreed and unsettled values |
| `GET /api/cases/<id>/image` | The original image. `?covered=1` gives the version sent to the model. |
| `GET /api/cases/<id>/locate?value=3430.24` | Boxes as fractions of the page, up to 6, or an empty list |
| `POST /api/cases/<id>/ask` `{"question"}` | `{"answer", "estimate"}` |
| `POST /api/cases/<id>/reply` `{"answer"}` | `{"reply"}` |
| `POST /api/cases/<id>/urdu` `{"reply"}` | `{"urdu"}` |
| `POST /api/cases/<id>/reread` | Retries a failed case |
| `DELETE /api/cases/<id>` | Removes the record and image |

The page asks for `/api/cases` every 2 seconds while any case is being read, and otherwise doesn't. Limit an upload to 100 MB. If the app closes during a reading, mark that case failed on the next start with "The app closed while this bill was being read. Select Read again."

## 6.6 Empty and error states

| State | Text |
|---|---|
| No cases | Add a customer's bill to start. PNG or JPG, one or more at a time. |
| No API key | The message from 3.8 across the top. Saved cases still work. |
| Value not found on the image | Couldn't find this value on the image. Check it by eye. |
| OCR not installed | Values can't be outlined because the OCR library isn't installed. |
