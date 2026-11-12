# Privacy policy for the maxwidth extension

maxwidth is a Firefox extension that widens the column a web page's main text sits in. It reads the layout of the pages you visit inside your browser and sends nothing anywhere, except a page report you choose to send.

## What stays in your browser

To get a site right on the next visit, maxwidth keeps two kinds of record per site in Firefox's extension storage on your device:

- Layout fixes: the CSS selectors of the boxes that held a page's text narrow and the style overrides that widened them, at most 10 per site.
- Whether you switched maxwidth off for that site.

Nothing is kept from private windows: there, fixes last only while the page is open, and switching maxwidth off holds until the page is reloaded. Removing the extension deletes everything it stored.

maxwidth makes no network requests on its own: no analytics, no identifiers, no update checks of its own (Firefox updates it through addons.mozilla.org).

## Page reports

A report is sent only when you click Report this page in the toolbar popup, review what it holds, and click Send. Firefox asks for your permission the first time. The report form shows everything that will be sent, exactly as it will be sent.

A report holds:

- The page's address without the part after `?` or `#`, unless you tick the box that includes it. That part can contain search terms, which is why it is off by default.
- The window's size and the extension's version.
- What maxwidth did on the page: its decision log and the style overrides it applied.
- The layout around the text: the names, classes, widths and layout properties of the elements that hold it, and of any element reaching past the window.
- The note you write, if any. Do not put personal information in it.

A report never holds the page's text, its images, form contents, cookies or anything typed into the page.

Reports go to `updates.waka.mx`, a server run by the developer. Each is stored as a file with the time it arrived and a random report ID, and nothing else: the server records no IP address and keeps no request log for reports. To limit abuse, it counts requests per address in memory only, at most 6 a minute, and accepts reports up to 128 KB.

Reports are used only to fix how maxwidth handles the reported page and to build tests that keep it fixed. They are not sold, shared or used for anything else. A report is kept while it is needed for that, and deleted on request.

## Deleting a report

Sending a report shows its ID. To have a report deleted, open an issue in [this repository](https://github.com/wakamex/maxwidth/issues) with that ID; the ID does not reveal what the report holds.

## Changes

Changes to this policy are made in this file, and its history is the record of them.
