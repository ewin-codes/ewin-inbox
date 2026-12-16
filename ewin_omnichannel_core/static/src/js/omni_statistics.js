import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { router } from "@web/core/browser/router";
import { useSetupAction } from "@web/search/action_hook";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const { DateTime } = luxon;

/**
 * A duration in seconds as a person reads it: "40 s", "2 min 10 s",
 * "3 h 10 min", "2 d 4 h". Nothing to show is a dash.
 */
export function formatDuration(seconds) {
    if (seconds === null || seconds === undefined) {
        return "—";
    }
    const s = Math.round(Math.abs(seconds));
    if (s < 60) {
        return _t("%(s)s s", { s });
    }
    const m = Math.floor(s / 60);
    if (m < 10 && s % 60) {
        return _t("%(m)s min %(s)s s", { m, s: s % 60 });
    }
    if (m < 60) {
        return _t("%(m)s min", { m });
    }
    const h = Math.floor(m / 60);
    if (h < 24) {
        return m % 60 ? _t("%(h)s h %(m)s min", { h, m: m % 60 }) : _t("%(h)s h", { h });
    }
    const d = Math.floor(h / 24);
    return h % 24 ? _t("%(d)s d %(h)s h", { d, h: h % 24 }) : _t("%(d)s d", { d });
}

/**
 * Columns over the hours, days or weeks of a period, one or two in each, and
 * the value of the tallest on the line it reaches.
 *
 * A row is { key, label, showLabel, side, domain, bars: [{ height, tone }],
 * tip: [{ name, value }] }; ``legend`` names the columns when there are two.
 * Without ``top`` there is nothing to draw: the text of ``empty`` instead.
 */
export class OmniStatsChart extends Component {
    static template = "ewin_omnichannel_core.OmniStatsChart";

    props = useProps({
        title: t.string(),
        empty: t.string(),
        top: t.string(),
        rows: t.array(),
        legend: t.array().optional(),
        onOpen: t.function(),
    });

    /** What a column says to a screen reader. */
    describe(row) {
        const parts = row.tip.map((part) => (part.name ? `${part.name} ${part.value}` : part.value));
        return `${row.label}: ${parts.join(", ")}`;
    }
}

/**
 * Statistics: how the Inbox did over a period, for the person who runs it.
 *
 * Six numbers on top, then requests by day, where they come from, messages
 * and the first response by day, who answered and what the requests were
 * about. Every number comes from
 * ``omnichannel.statistics.get_overview`` together with the domain of the
 * records it counts, and a click opens exactly that list.
 */
export class OmniStatistics extends Component {
    static template = "ewin_omnichannel_core.OmniStatistics";
    static components = { OmniStatsChart };

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        // the period and the filters come back from the breadcrumb
        // (props.state) or from the address (router), in that order
        const restored = this.props.state || {};
        const url = router.current || {};
        this.state = proxy({
            period: restored.period || url.period || "7d",
            dateFrom: restored.dateFrom || url.date_from || "",
            dateTo: restored.dateTo || url.date_to || "",
            channelId: restored.channelId || parseInt(url.channel) || 0,
            operatorId: restored.operatorId || parseInt(url.operator) || 0,
            filters: { channels: [], operators: [] },
            data: null,
        });
        // Back from a list opened here comes back to the same period.
        useSetupAction({
            getLocalState: () => ({
                period: this.state.period,
                dateFrom: this.state.dateFrom,
                dateTo: this.state.dateTo,
                channelId: this.state.channelId,
                operatorId: this.state.operatorId,
            }),
        });
        onWillStart(async () => {
            const [filters] = await Promise.all([
                this.orm.call("omnichannel.statistics", "get_filters", []),
                this.load(),
            ]);
            this.state.filters = filters;
        });
    }

    get periods() {
        return [
            { key: "today", label: _t("Today") },
            { key: "7d", label: _t("7 days") },
            { key: "30d", label: _t("30 days") },
            { key: "custom", label: _t("Period") },
        ];
    }

    async load() {
        const { period, dateFrom, dateTo, channelId, operatorId } = this.state;
        if (period === "custom" && !(dateFrom && dateTo)) {
            return;
        }
        // in the address too, so the browser's Back and a shared link keep them
        this.props.updateActionState?.({
            period,
            date_from: period === "custom" ? dateFrom : undefined,
            date_to: period === "custom" ? dateTo : undefined,
            channel: channelId || undefined,
            operator: operatorId || undefined,
        });
        // a slower answer to an earlier choice must not land under the newer one
        const call = (this.lastCall = (this.lastCall || 0) + 1);
        const data = await this.orm.call("omnichannel.statistics", "get_overview", [], {
            period,
            date_from: period === "custom" ? dateFrom : null,
            date_to: period === "custom" ? dateTo : null,
            channel_id: channelId || null,
            operator_id: operatorId || null,
        });
        if (call === this.lastCall) {
            this.state.data = data;
        }
    }

    setPeriod(period) {
        this.state.period = period;
        if (period === "custom" && !this.state.dateFrom) {
            const today = DateTime.local();
            this.state.dateTo = today.toISODate();
            this.state.dateFrom = today.minus({ days: 6 }).toISODate();
        }
        this.load();
    }

    setFilter(name, ev) {
        this.state[name] = name.startsWith("date") ? ev.target.value : parseInt(ev.target.value) || 0;
        this.load();
    }

    // -- the numbers -------------------------------------------------------

    get tiles() {
        const t = this.state.data.tiles;
        const percent = (part, total) => (total ? `${Math.round((part / total) * 100)}%` : "—");
        return [
            {
                key: "requests",
                label: _t("New requests"),
                value: String(t.requests.value),
                note: this.countChange(t.requests.value, t.requests.previous),
                domain: t.requests.domain,
            },
            {
                key: "answered",
                label: _t("Got an answer"),
                value: percent(t.answered.value, t.answered.total),
                note: { text: _t("%(n)s of %(total)s", { n: t.answered.value, total: t.answered.total }) },
                domain: t.answered.domain,
                listName: _t("Requests without an answer"),
            },
            {
                key: "first_response",
                label: _t("First response"),
                value: formatDuration(t.first_response.value),
                note: this.durationChange(t.first_response.value, t.first_response.previous),
                domain: t.first_response.domain,
                // the slowest answers first: they are what the number hides
                orderBy: [{ name: "first_response_seconds", asc: false }],
            },
            {
                key: "resolution",
                label: _t("Time to resolve"),
                value: formatDuration(t.resolution.value),
                note: this.durationChange(t.resolution.value, t.resolution.previous),
                domain: t.resolution.domain,
                listName: _t("Resolved requests"),
            },
            {
                key: "bot_only",
                label: _t("Handled by the bot"),
                value: percent(t.bot_only.value, t.bot_only.total),
                note: { text: _t("%(n)s without an operator", { n: t.bot_only.value }) },
                domain: t.bot_only.domain,
            },
            {
                key: "waiting",
                label: _t("Waiting for an answer now"),
                value: String(t.waiting.value),
                note: {
                    text: t.waiting.value
                        ? _t("the longest %(time)s", { time: formatDuration(t.waiting.longest) })
                        : _t("nobody is waiting"),
                },
                domain: t.waiting.domain,
                model: "omnichannel.conversation",
            },
        ];
    }

    /** The change of a count against the previous period: neither good nor bad. */
    countChange(value, previous) {
        if (!previous) {
            return { text: _t("nothing in the previous period") };
        }
        const change = Math.round(((value - previous) / previous) * 100);
        const sign = change > 0 ? "+" : change < 0 ? "−" : "";
        return { text: _t("%(change)s vs the previous period", { change: `${sign}${Math.abs(change)}%` }) };
    }

    /** The change of a median time: shorter is better. */
    durationChange(value, previous) {
        if (value === null || previous === null || value === previous) {
            return { text: _t("median") };
        }
        const diff = value - previous;
        return {
            text: _t("median, %(change)s", { change: `${diff > 0 ? "+" : "−"}${formatDuration(diff)}` }),
            tone: diff < 0 ? "better" : "worse",
        };
    }

    /** What the charts share: the hour, day or week of each column and where its note opens. */
    chartRows(rows, draw) {
        const every = Math.ceil(rows.length / 12);
        return rows.map((row, index) => ({
            key: row.key,
            label: this.bucketLabel(row.key, this.state.data.period.bucket),
            showLabel: index % every === 0,
            side: index < rows.length / 4 ? "start" : index >= (rows.length * 3) / 4 ? "end" : "middle",
            ...draw(row),
        }));
    }

    get requestsChart() {
        const { series } = this.state.data;
        const max = Math.max(0, ...series.map((row) => row.value));
        return {
            title: this.byBucket(_t("New requests by hour"), _t("New requests by day"), _t("New requests by week")),
            empty: _t("No requests in this period."),
            top: max ? String(max) : "",
            rows: this.chartRows(series, (row) => ({
                bars: [{ height: (row.value / max) * 100 }],
                tip: [{ value: String(row.value) }],
                domain: row.domain,
            })),
            onOpen: (row) => this.open(row.label, row.domain),
        };
    }

    get messagesChart() {
        const { messages } = this.state.data;
        const max = Math.max(0, ...messages.map((row) => Math.max(row.inbound, row.outbound)));
        const received = _t("Received");
        const sent = _t("Sent");
        return {
            title: this.byBucket(_t("Messages by hour"), _t("Messages by day"), _t("Messages by week")),
            empty: _t("No messages in this period."),
            top: max ? String(max) : "",
            legend: [{ tone: "in", name: received }, { tone: "out", name: sent }],
            rows: this.chartRows(messages, (row) => ({
                bars: [
                    { tone: "in", height: (row.inbound / max) * 100 },
                    { tone: "out", height: (row.outbound / max) * 100 },
                ],
                tip: [
                    { name: received, value: String(row.inbound) },
                    { name: sent, value: String(row.outbound) },
                ],
                domain: row.domain,
            })),
            onOpen: (row) => this.open(row.label, row.domain, "omnichannel.message"),
        };
    }

    get responseChart() {
        const { series } = this.state.data;
        const answered = series.filter((row) => row.first_response !== null);
        // a second at least: everyone answered at once is still a chart
        const max = Math.max(1, ...answered.map((row) => row.first_response));
        return {
            title: this.byBucket(
                _t("First response by hour, median"),
                _t("First response by day, median"),
                _t("First response by week, median")
            ),
            empty: _t("Nobody answered in this period."),
            top: answered.length ? formatDuration(max) : "",
            rows: this.chartRows(series, (row) => ({
                bars: [{ height: ((row.first_response || 0) / max) * 100 }],
                tip: [{ value: formatDuration(row.first_response) }],
                domain: row.answered_domain,
            })),
            onOpen: (row) =>
                this.open(row.label, row.domain, undefined, [{ name: "first_response_seconds", asc: false }]),
        };
    }

    byBucket(hour, day, week) {
        return { hour, day, week }[this.state.data.period.bucket];
    }

    bucketLabel(key, bucket) {
        if (bucket === "hour") {
            return `${key.slice(11, 13)}:00`;
        }
        const day = DateTime.fromISO(key);
        if (bucket === "week") {
            return day.toFormat("d LLL");
        }
        return this.state.data.series.length <= 7 ? day.toFormat("ccc d") : day.toFormat("d.LL");
    }

    bars(rows) {
        const max = Math.max(1, ...rows.map((row) => row.value));
        return rows.map((row) => ({ ...row, width: (row.value / max) * 100 }));
    }

    get topicsTitle() {
        return this.state.data.topics.kind === "reasons"
            ? _t("Why they were closed")
            : _t("What they come with");
    }

    get isEmpty() {
        const t = this.state.data.tiles;
        return !t.requests.value && !t.waiting.value;
    }

    formatDuration(seconds) {
        return formatDuration(seconds);
    }

    // -- the lists behind them -----------------------------------------------

    open(name, domain, model = "omnichannel.episode", orderBy = undefined) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            domain,
            views: [[false, "list"], [false, "form"]],
            context: { create: false },
        }, orderBy ? { props: { orderBy } } : {});
    }

    openTile(tile) {
        this.open(tile.listName || tile.label, tile.domain, tile.model, tile.orderBy);
    }
}

registry.category("actions").add("ewin_omnichannel_core.statistics", OmniStatistics);
