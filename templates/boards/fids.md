- **The board is a window** from about 12 hours back to 18 hours ahead. A flight stays on it for hours after it is done,
  so `gone_at` does not say when it left.
- **The day before is cleared after midnight.** A flight that is still delayed then leaves the board without a
  final status, so its last status here can be `Delayed` or `On Time` although it flew.
- **Dates come from the weekday.** The board's own date column is wrong for tomorrow's flights and for international
  ones, so a flight's date is worked out from the weekday the board shows next to its scheduled time.
- **The board does not number its flights**, so `id` is the flight number, with `-2`, `-3` and so on for further
  flights with the same number on one day.
- **The board is in Persian only.** English names are the archive's translations. `board_status` has the board's own
  words, and `dispatch_status` and `remark` are read from it. While the board shows
  only a stage, such as check-in, `dispatch_status` is `null`. A name without a translation has `null` for `en`.
- `board_registration` and `board_aircraft` are as the board shows them. Mehrabad's are good. Other airports often leave
  them empty or fill in the wrong aircraft, so use the files under `aircraft/` instead.
- The board has no gates and no baggage belts for most flights.
