/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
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

/** What the section is for and how to use it. */
export class OmniConfigGuide extends Component {
    static template = "ewin_omnichannel_core.ConfigGuide";
    static components = { OmniSetupIcon };
    static props = { section: Object, onHide: Function };
}

/**
 * The header of the Configuration pages: the title on the left, the buttons on the right, and under them the guide of
 * the section. A list opens with the guide until the user hides it; a form has it behind the "How it works" button.
 */
export class OmniConfigPanel extends ControlPanel {
    static template = "ewin_omnichannel_core.ConfigPanel";
    static components = { ...ControlPanel.components, OmniConfigGuide, OmniSetupIcon };

    setup() {
        super.setup();
        const resModel = this.env.searchModel?.resModel;
        this.section = sectionOf(resModel);
        this.guideKey = `ewin_omnichannel.guide_hidden.${resModel}`;
        this.isList = this.env.config.viewType === "list";
        this.guide = useState({
            open: Boolean(this.section.title) && this.isList && !browser.localStorage.getItem(this.guideKey),
        });
    }

    get title() {
        return this.breadcrumbs.at(-1)?.name || "";
    }

    get parent() {
        return this.breadcrumbs.at(-2);
    }

    toggleGuide() {
        this.guide.open = !this.guide.open;
        if (!this.isList) {
            return;
        }
        if (this.guide.open) {
            browser.localStorage.removeItem(this.guideKey);
        } else {
            browser.localStorage.setItem(this.guideKey, "1");
        }
    }
}

/** Save and cancel as buttons with words, there while the record has something to save. */
export class OmniFormButtons extends FormStatusIndicator {
    static template = "ewin_omnichannel_core.ConfigFormButtons";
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
}

export class OmniConfigListController extends ListController {
    static template = "ewin_omnichannel_core.ConfigListView";
    static components = { ...ListController.components, CogMenu: OmniListActions, OmniSetupIcon };

    get createLabel() {
        return sectionOf(this.props.resModel).create || _t("New");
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
    ControlPanel: OmniConfigPanel,
});
