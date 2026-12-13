import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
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
 * Statistics: how the Inbox did over a period, for the person who runs it.
 *
 * Six numbers on top, then requests by day, where they come from, who
 * answered them and what they were about. Every number comes from
 * ``omnichannel.statistics.get_overview`` together with the domain of the
 * records it counts, and a click opens exactly that list.
 */
export class OmniStatistics extends Component {
    static template = "ewin_omnichannel_core.OmniStatistics";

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

    get series() {
        const { series, period } = this.state.data;
        const max = Math.max(1, ...series.map((row) => row.value));
        const every = Math.ceil(series.length / 12);
        return series.map((row, index) => ({
            ...row,
            height: (row.value / max) * 100,
            label: this.bucketLabel(row.key, period.bucket),
            showLabel: index % every === 0,
        }));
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

    get seriesTitle() {
        const bucket = this.state.data.period.bucket;
        return bucket === "hour"
            ? _t("New requests by hour")
            : bucket === "week"
            ? _t("New requests by week")
            : _t("New requests by day");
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
