# Grid Pulse

Explore captured electricity data for British Columbia, Nova Scotia and Prince Edward Island. Inspect reported load and wind observations by province and date and export the selection.

<!-- coolcode:guide -->
Choose British Columbia and a date to inspect BC Hydro’s hourly control-area load. Switch to Nova Scotia or PEI and select wind generation. Each source has its own observation time and cadence, so compare like measurements within the same feed.
Read daily load summaries for provinces with sufficient published observations.
 Statistics Canada reports generation from all classes of producer. The total and its component series overlap. Older turbine categories and newer fuel aggregates can cover the same production. Compare a single series over time and use the published total for a provincial total. Blank observations are omitted.
The Ontario monthly generation summary compares output in MWh with the same month one year earlier and links to IESO’s hourly demand in MW.
Choose two provinces or territories and one month to compare published generation and its share of each local total. See the Quebec and BC hydro comparison for August 2026. Missing series display a dash and the original status flags follow the MWh figures.
<!-- /coolcode:guide -->

[Quebec and BC hydro comparison for August 2026](https://coolcode.ca/gridpulse/monthly-generation/quebec-bc-hydro-2026-08/)


[BC Hydro](https://www.bchydro.com/energy-in-bc/operations/transmission/transmission-system/balancing-authority-load-data.html) publishes hour-ending values. [Nova Scotia Power](https://resourcesprd-nspower.aws.silvertech.net/oasis/current_report.shtml) publishes two-minute averages and the current clock time. The [PEI Electricity Data project](https://energy.reinvented.net/) mirrors provincial readings and provides a Unix observation timestamp. The Maritime feeds are point captures in the first edition. Future collections can retain up to 2,200 observations per province. These feeds are listed by [CCEI](https://energy-information.canada.ca/en/resources/high-frequency-electricity-data). For Ontario forecast accuracy, see [Grid Receipt](https://coolcode.ca/gridreceipt/).

## Expand or customize

Install the collector-only dependency with `python3 -m pip install -r scripts/requirements-collect.txt` and run `python3 scripts/collect.py`. Original observation labels and units are retained. Review the series counts and source dates before committing a new capture. Add a source adapter in the collector for an additional province. Run `node --test tests/*.test.mjs`, `python3 -m unittest discover -s tests -v` and `python3 scripts/build.py`. The browser uses the static capture and does not contact the utility feeds.

The offline build also publishes `/records/` and a project sitemap from the same saved data used by the browser. The index links to each reported result, the source and a preselected explorer.

## Electricity generation by Canadian province and month

Look up monthly electricity production in megawatt hours by province, territory and generation type. [Open the collection](https://coolcode.ca/gridpulse/monthly-generation/).

Edit the source URLs and example in `feature.json`. Run `python3 scripts/refresh_feature.py` to rebuild the saved collection, then run the normal project tests and build. Source dates and field definitions appear beside the results.
