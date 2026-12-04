# Grid Pulse

Explore captured electricity data for British Columbia, Nova Scotia and Prince Edward Island. Inspect reported load and wind observations by province and date and export the selection.

<!-- coolcode:guide -->
Start with Nova Scotia’s hourly load archive and open the day with the highest saved reading. Switch to actual daily peaks, monthly wind energy or recent load and wind snapshots. Each snapshot averages two minutes and checks can be hours apart. Missing hours stay blank. Select a year, month or day, inspect a dot and export the full selection. PEI’s gauge archive usually samples every 15 minutes.
 Statistics Canada reports generation from all classes of producer. The total and its component series overlap. Older turbine categories and newer fuel aggregates can cover the same production. Compare a single series over time and use the published total for a provincial total. Blank observations are omitted.
The Ontario monthly generation summary compares output in MWh with the same month one year earlier and links to IESO’s hourly demand in MW.
Choose two provinces or territories and one month to compare published generation and its share of each local total. See the Quebec and BC hydro comparison for August 2026. Missing series display a dash and the original status flags follow the MWh figures.
<!-- /coolcode:guide -->

[Quebec and BC hydro comparison for August 2026](https://coolcode.ca/gridpulse/monthly-generation/quebec-bc-hydro-2026-08/)


[British Columbia’s hourly figures](https://www.bchydro.com/energy-in-bc/operations/transmission/transmission-system/balancing-authority-load-data.html) use BC Hydro’s hour-ending labels. The [Nova Scotia guide](https://coolcode.ca/gridpulse/records/nova-scotia/) combines saved annual files since 2022 for [official hourly in-province load](https://www.nspower.ca/oasis/monthly-reports/hourly-total-net-nova-scotia-load) with separate snapshots of the [operator’s two-minute report](https://resourcesprd-nspower.aws.silvertech.net/oasis/current_report.shtml). The hourly series is released in arrears and the publisher documents a loss of data in April 2025. No missing hours are filled. The sampled two-minute reports do not provide continuous daily coverage.

The [Prince Edward Island guide](https://coolcode.ca/gridpulse/records/prince-edward-island/) shows the latest 15 source-calendar dates in the [PEI Electricity Data CSV archive](https://energy.reinvented.net/archive/index.php). This independent archive preserves the [province’s gauges](https://www.princeedwardisland.ca/en/feature/renewable-energy-indicators), omitting net-metered production. Archived time labels have no UTC offset. Original UTC-labelled point readings remain a separate selection. The browser fetches only saved files from CoolCode.

[Statistics Canada table 25-10-0016-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510001601) supplies independent monthly generation, receipts, deliveries and electricity available within each province in MWh. Each provincial guide provides all four measures, source flags and downloadable history from 2008. Monthly generation by fuel comes from the separate table 25-10-0015-01 and can have a different latest month. Federal data are used under the [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/reference/licence); attribution does not imply endorsement.

## Expand or customize

Run `python3 scripts/atlantic_power.py SOURCE` for an independent Atlantic update. `refresh-ns.yml` requests `ns-points` hourly. `refresh-atlantic.yml` requests `pe-archive` daily. Scheduled checks can be delayed or missed. Sources `ns-hourly` and `balance` run monthly alongside the existing generation collector in `refresh-feature.yml`. A failed source retains its saved edition and check date. The build reads these same captures to generate the explorer choices, provincial guides, CSVs and sitemap.

The [hourly load archive](https://coolcode.ca/gridpulse/?series=ns&source=archive) is the default Nova Scotia view. The monthly collector reads the newest two nonempty annual files and retains prior completed years. Run `python3 scripts/ns_history.py` to rebuild the separate 2022–2024 files. Extend its year list only after checking the publisher’s date formats and midnight convention. Each packed date has 24 hour-ending slots. Identical repeated clock labels collapse to one reading, conflicting duplicates stop import and null slots remain missing. The offline build combines these files and updates the published hourly status count. Its check timestamp refers to the recent files. Earlier files carry their own dates in the provincial guide.

[Load and wind snapshots](https://coolcode.ca/gridpulse/?series=ns&source=point) retain the operator’s local clock labels, which have no offset. Each distinct label represents one saved report. Checks at the same label replace that value. The [daily peak series](https://coolcode.ca/gridpulse/?series=ns&source=peaks) keeps one actual peak per reporting date from the five-day history, excluding forecasts. Missed days can fall out of the operator window. Neither series reconstructs missing samples. [Monthly wind energy](https://coolcode.ca/gridpulse/?series=ns&source=wind) comes from the Wind power turbine row in Statistics Canada table 25-10-0015-01. It measures MWh over a month. A snapshot measures MW.

After a local refresh, run the tests and offline build below, review changed captures, commit the source files and push to main to publish. Keep generated dist files out of git.

To refresh the original three-feed capture, install the collector-only dependency with `python3 -m pip install -r scripts/requirements-collect.txt` and run `python3 scripts/collect.py`. Original observation labels and units are retained. Review the series counts and source dates before committing a new capture. Add a source adapter in the collector for an additional province. Run `node --test tests/*.test.mjs`, `python3 -m unittest discover -s tests -v` and `python3 scripts/build.py`. The browser uses the static capture and does not contact the utility feeds.

The offline build also publishes `/records/` and a project sitemap from the same saved data used by the browser. The index links to each reported result, the source and a preselected explorer.

## Electricity generation by Canadian province and month

Look up monthly electricity production in megawatt hours by province, territory and generation type. [Open the collection](https://coolcode.ca/gridpulse/monthly-generation/).

Edit the source URLs and example in `feature.json`. Run `python3 scripts/refresh_feature.py` to rebuild the saved collection, then run the normal project tests and build. Source dates and field definitions appear beside the results.
