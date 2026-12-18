import { Component, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { OmniSetupDisclosure } from "./disclosure";
import { OmniSetupIcon } from "./icon";
import { OmniSetupStepper } from "./stepper";

const MODEL = "omnichannel.setup.wizard";
export const RESUME_KEY = "ewin_inbox_setup";

/**
 * The setup window of EWIN Inbox: pick the channels, install their modules, connect each, see how to try them.
 * The wizard record on the server keeps the state and does the work; the window writes what was typed, calls the
 * step's action and shows the state it gets back. A channel step is drawn from what its connector describes, so a
 * connector has no code here. A secret typed here never comes back from the server.
 */
export class InboxSetupWizard extends Component {
    static template = "ewin_omnichannel_core.InboxSetupWizard";
    static components = { OmniSetupDisclosure, OmniSetupIcon, OmniSetupStepper };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = proxy({ data: null, busy: false, values: {}, shown: {} });
        onWillStart(async () => {
            const codes = this.props.action?.context?.setup_codes || null;
            this.wizardId = await this.orm.call(MODEL, "action_start", [codes]);
            this.load(await this.call("wizard_state"));
        });
        // the page under the window (an empty Inbox with its offer, the Channels cards) shows what was connected
        this.connected = false;
        onWillUnmount(() => {
            if (this.connected) {
                this.action.doAction({ type: "ir.actions.client", tag: "soft_reload" });
            }
        });
    }

    call(method, ...args) {
        return this.orm.call(MODEL, method, [[this.wizardId], ...args]);
    }

    /** The step as the server sees it. ``keepSecrets``: a step redrawn while the person types keeps the secrets
     * already typed, since the server never sends them back. */
    load(data, keepSecrets = false) {
        const fields = (data.channel && data.channel.fields) || [];
        const typed = this.state.values;
        this.state.data = data;
        this.state.values = Object.fromEntries(fields.map((field) => [
            field.name,
            keepSecrets && field.type === "secret" && typed[field.name] ? typed[field.name] : field.value ?? "",
        ]));
    }

    /** One request at a time: a second press while one runs does nothing. */
    async run(method, ...args) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            return await this.call(method, ...args);
        } finally {
            this.state.busy = false;
        }
    }

    async step(method, ...args) {
        const data = await this.run(method, ...args);
        if (data) {
            this.load(data);
        }
    }

    get stepCount() {
        const { steps, current } = this.state.data;
        return _t("Step %(step)s of %(count)s", { step: Math.min(current + 1, steps.length), count: steps.length });
    }

    // ---- channels

    get selectedCount() {
        return this.state.data.cards.filter((card) => card.selected).length;
    }

    get selectedLabel() {
        return _t("Selected: %s", this.selectedCount);
    }

    /** The channels the wizard connects; add-ons and what is connected on request stand apart. */
    get channelCards() {
        return this.state.data.cards.filter((card) => card.kind !== "contact" && card.kind !== "addon");
    }

    get addonCards() {
        return this.state.data.cards.filter((card) => card.kind === "addon");
    }

    get personalCards() {
        return this.state.data.cards.filter((card) => card.kind === "contact");
    }

    get hasInstallable() {
        return [...this.channelCards, ...this.addonCards].some((card) => card.module_state === "installable");
    }

    toggle(card) {
        if (!card.selectable) {
            return;
        }
        const codes = this.state.data.cards
            .filter((other) => (other.code === card.code ? !other.selected : other.selected))
            .map((other) => other.code);
        return this.step("wizard_write", { selected: codes });
    }

    next() {
        return this.step("action_next");
    }

    // ---- install

    /** Odoo installs the modules; the page reloads and the window opens again on the first channel. */
    async install() {
        const result = await this.run("action_install");
        if (result && result.reload) {
            browser.sessionStorage.setItem(RESUME_KEY, JSON.stringify({ codes: result.codes }));
            browser.location.reload();
        }
    }

    // ---- a channel

    get checkLabel() {
        return this.state.data.channel.check_label || _t("Check and continue");
    }

    get savedHint() {
        return _t("Saved: paste a new one only to change it");
    }

    get offlineHelpTitle() {
        return _t("How to fix it");
    }

    appsLabel(row) {
        return _t("Installs these Odoo apps too: %s", row.apps);
    }

    get detailsTitle() {
        return _t("Details");
    }

    inputType(field) {
        return field.type === "number" ? "number" : field.type === "email" ? "email" : "text";
    }

    isChosen(field, option) {
        return `${option[0]}` === `${this.state.values[field.name]}`;
    }

    eyeTitle(field) {
        return this.state.shown[field.name] ? _t("Hide") : _t("Show");
    }

    onInput(field, ev) {
        this.state.values[field.name] = ev.target.value;
    }

    /** A field that changes the step (an address that brings its servers) is saved at once and the step redrawn. */
    onChange(field, ev) {
        this.state.values[field.name] = ev.target.value;
        if (field.refresh) {
            return this.refresh();
        }
    }

    /** Only what is not secret goes to the server here: a secret is sent with Check and continue. */
    async refresh() {
        const values = { ...this.state.values };
        for (const field of this.state.data.channel.fields) {
            if (field.type === "secret") {
                delete values[field.name];
            }
        }
        const data = await this.run("wizard_write", { fields: values });
        if (data) {
            this.load(data, true);
        }
    }

    async copy(value) {
        await browser.navigator.clipboard.writeText(value);
        this.notification.add(_t("Copied"), { type: "success" });
    }

    async check() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            await this.call("wizard_write", { fields: { ...this.state.values } });
            const { code } = this.state.data.channel;
            this.load(await this.call("action_check"));
            const { step, channel } = this.state.data;
            this.connected = this.connected || step !== "channel" || channel.code !== code;
        } finally {
            this.state.busy = false;
        }
    }

    back() {
        return this.step("action_back");
    }

    // ---- done

    openInbox() {
        this.connected = false; // the Inbox opens anew
        return this.action.doAction("ewin_omnichannel_core.action_conversation_inbox", { clearBreadcrumbs: true });
    }

    openExtras() {
        this.connected = false;
        return this.action.doAction("ewin_omnichannel_core.action_extras", { clearBreadcrumbs: true });
    }
}

registry.category("actions").add("ewin_omnichannel_core.setup_wizard", InboxSetupWizard);
