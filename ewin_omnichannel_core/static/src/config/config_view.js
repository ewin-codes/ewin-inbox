/** @odoo-module **/

import { Component, reactive, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useBus } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { FormCogMenu } from "@web/views/form/form_cog_menu/form_cog_menu";
import { FormController } from "@web/views/form/form_controller";
import { FormStatusIndicator } from "@web/views/form/form_status_indicator/form_status_indicator";
import { formView } from "@web/views/form/form_view";
import { ListCogMenu } from "@web/views/list/list_cog_menu";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { OmniSetupIcon } from "../setup/icon";
import { configSections } from "./config_sections";

const sectionOf = (resModel) => configSections.get(resModel, null)?.() || {};

/** Saves under way on the page, whoever started them: the button, a row left for another one, the page being left. */
const saves = reactive({ count: 0 });

/** Show on the Save button that ``model`` saves, at least half a second: a save is often quicker than an eye. */
async function showSaving(model) {
    saves.count++;
    const seen = new Promise((resolve) => browser.setTimeout(resolve, 500));
    await Promise.all([model.mutex.getUnlockedDef(), seen]);
    saves.count--;
}

/** What the section is for and how to use it. */
export class OmniConfigGuide extends Component {
    static template = "ewin_omnichannel_core.ConfigGuide";
    static components = { OmniSetupIcon };
    static props = { section: Object, onHide: Function };
}

/**
 * The header of the Configuration pages: the title, the buttons and the search in one line, and under them the guide
 * of the section, opened and closed with "How it works".
 */
export class OmniConfigPanel extends ControlPanel {
    static template = "ewin_omnichannel_core.ConfigPanel";
    static components = { ...ControlPanel.components, OmniConfigGuide, OmniSetupIcon };

    setup() {
        super.setup();
        this.section = sectionOf(this.env.searchModel?.resModel);
        this.isList = this.env.config.viewType === "list";
        this.guide = useState({ open: false });
    }

    get title() {
        return this.breadcrumbs.at(-1)?.name || "";
    }

    get parent() {
        return this.breadcrumbs.at(-2);
    }

    toggleGuide() {
        this.guide.open = !this.guide.open;
    }
}

/** Save as a button that is always there, inactive while there is nothing to save; cancel comes with a change. */
export class OmniFormButtons extends FormStatusIndicator {
    static template = "ewin_omnichannel_core.ConfigFormButtons";
    static components = { OmniSetupIcon };

    // not super.setup(): it switches the button on and off by itself, past the template
    setup() {
        this.state = useState({ fieldIsDirty: false });
        this.saves = useState(saves);
        useBus(this.props.model.bus, "FIELD_IS_DIRTY", (ev) => (this.state.fieldIsDirty = ev.detail));
    }

    get canSave() {
        return !this.saves.count && (this.props.model.root.isNew || this.indicatorMode === "dirty");
    }
}

export class OmniFormActions extends FormCogMenu {
    static template = "ewin_omnichannel_core.ConfigFormActions";
    static components = { ...FormCogMenu.components, OmniSetupIcon };
}

export class OmniListActions extends ListCogMenu {
    static template = "ewin_omnichannel_core.ConfigListActions";
    static components = { ...ListCogMenu.components, OmniSetupIcon };
}

export class OmniConfigFormController extends FormController {
    static template = "ewin_omnichannel_core.ConfigFormView";
    static components = {
        ...FormController.components,
        FormStatusIndicator: OmniFormButtons,
        CogMenu: OmniFormActions,
        OmniSetupIcon,
    };

    get createLabel() {
        return sectionOf(this.props.resModel).create || _t("New");
    }

    displayName() {
        return this.model.root.isNew ? this.createLabel : super.displayName();
    }

    onWillSaveRecord() {
        showSaving(this.model);
        return super.onWillSaveRecord(...arguments);
    }
}

export class OmniConfigListController extends ListController {
    static template = "ewin_omnichannel_core.ConfigListView";
    static components = { ...ListController.components, CogMenu: OmniListActions, OmniSetupIcon };

    setup() {
        super.setup();
        this.saves = useState(saves);
        this.row = useState({ fieldIsDirty: false });
        useBus(this.model.bus, "FIELD_IS_DIRTY", (ev) => (this.row.fieldIsDirty = ev.detail));
    }

    get createLabel() {
        return sectionOf(this.props.resModel).create || _t("New");
    }

    /** A row is saved with the button or by itself, once the user goes to another one. */
    get canSaveRow() {
        const row = this.editedRecord;
        return Boolean(row) && !this.saves.count && (row.isNew || row.dirty || this.row.fieldIsDirty);
    }

    onWillSaveRecord() {
        showSaving(this.model);
        return super.onWillSaveRecord(...arguments);
    }
}

registry.category("views").add("omni_config_form", {
    ...formView,
    Controller: OmniConfigFormController,
    ControlPanel: OmniConfigPanel,
});
registry.category("views").add("omni_config_list", {
    ...listView,
    Controller: OmniConfigListController,
    buttonTemplate: "ewin_omnichannel_core.ConfigListButtons",
    ControlPanel: OmniConfigPanel,
});
