# Grid Pulse

Explore captured electricity data for British Columbia, Nova Scotia and Prince Edward Island. Inspect reported load and wind observations by province and date and export the selection.

<!-- coolcode:guide -->
Open the PEI or Nova Scotia guide for electricity load, wind, and monthly receipts and deliveries. In the explorer, choose a province and data source, select a measurement and export the dates you need. Nova Scotia has separate hourly net load and two-minute report captures. PEI’s recent archive usually samples the province’s gauges every 15 minutes. Each source reports its own observation and check dates.
 Statistics Canada reports generation from all classes of producer. The total and its component series overlap. Older turbine categories and newer fuel aggregates can cover the same production. Compare a single series over time and use the published total for a provincial total. Blank observations are omitted.
The Ontario monthly generation summary compares output in MWh with the same month one year earlier and links to IESO’s hourly demand in MW.
Choose two provinces or territories and one month to compare published generation and its share of each local total. See the Quebec and BC hydro comparison for August 2026. Missing series display a dash and the original status flags follow the MWh figures.
<!-- /coolcode:guide -->

[Quebec and BC hydro comparison for August 2026](https://coolcode.ca/gridpulse/monthly-generation/quebec-bc-hydro-2026-08/)


[British Columbia’s hourly figures](https://www.bchydro.com/energy-in-bc/operations/transmission/transmission-system/balancing-authority-load-data.html) use BC Hydro’s hour-ending labels. The [Nova Scotia guide](https://coolcode.ca/gridpulse/records/nova-scotia/) combines the two newest available years of [official hourly in-province load](https://www.nspower.ca/oasis/monthly-reports/hourly-total-net-nova-scotia-load) with separate snapshots of the [operator’s two-minute report](https://resourcesprd-nspower.aws.silvertech.net/oasis/current_report.shtml). The hourly series is released in arrears and the publisher documents a loss of data in April 2025. No missing hours are filled. The sampled two-minute reports do not provide continuous daily coverage.

The [Prince Edward Island guide](https://coolcode.ca/gridpulse/records/prince-edward-island/) shows the latest 15 source-calendar dates in the [PEI Electricity Data CSV archive](https://energy.reinvented.net/archive/index.php). This independent archive preserves the [province’s gauges](https://www.princeedwardisland.ca/en/feature/renewable-energy-indicators), omitting net-metered production. Archived time labels have no UTC offset. Original UTC-labelled point readings remain a separate selection. The browser fetches only saved files from CoolCode.

[Statistics Canada table 25-10-0016-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510001601) supplies independent monthly generation, receipts, deliveries and electricity available within each province in MWh. Each provincial guide provides all four measures, source flags and downloadable history from 2008. Monthly generation by fuel comes from the separate table 25-10-0015-01 and can have a different latest month. Federal data are used under the [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/reference/licence); attribution does not imply endorsement.

## Expand or customize

Run `python3 scripts/atlantic_power.py SOURCE` for an independent Atlantic update. Sources `ns-points` and `pe-archive` run daily in `refresh-atlantic.yml`. Sources `ns-hourly` and `balance` run monthly alongside the existing generation collector in `refresh-feature.yml`. A failed source retains its saved edition and check date. The build reads these same captures to generate the explorer choices, provincial guides, CSVs and sitemap.

To refresh the original three-feed capture, install the collector-only dependency with `python3 -m pip install -r scripts/requirements-collect.txt` and run `python3 scripts/collect.py`. Original observation labels and units are retained. Review the series counts and source dates before committing a new capture. Add a source adapter in the collector for an additional province. Run `node --test tests/*.test.mjs`, `python3 -m unittest discover -s tests -v` and `python3 scripts/build.py`. The browser uses the static capture and does not contact the utility feeds.

The offline build also publishes `/records/` and a project sitemap from the same saved data used by the browser. The index links to each reported result, the source and a preselected explorer.

## Electricity generation by Canadian province and month

Look up monthly electricity production in megawatt hours by province, territory and generation type. [Open the collection](https://coolcode.ca/gridpulse/monthly-generation/).

Edit the source URLs and example in `feature.json`. Run `python3 scripts/refresh_feature.py` to rebuild the saved collection, then run the normal project tests and build. Source dates and field definitions appear beside the results.
