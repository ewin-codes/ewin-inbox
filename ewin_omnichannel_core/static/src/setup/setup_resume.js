/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { RESUME_KEY } from "./setup_wizard";

/**
 * The setup window reloads the page once Odoo has installed the modules of the picked channels. After the reload
 * this opens the window again with the same channels: it goes straight to the first channel's step.
 */
export const omniSetupResumeService = {
    dependencies: ["action"],
    start(env, { action }) {
        const saved = browser.sessionStorage.getItem(RESUME_KEY);
        if (!saved) {
            return;
        }
        browser.sessionStorage.removeItem(RESUME_KEY);
        let codes;
        try {
            codes = JSON.parse(saved).codes;
        } catch {
            return;
        }
        // The web client loads the action of the address after WEB_CLIENT_READY, and loading it closes or replaces
        // an open dialog: the window opens once that first action is on screen.
        let opened = false;
        const open = () => {
            if (opened) {
                return;
            }
            opened = true;
            env.bus.removeEventListener("ACTION_MANAGER:UI-UPDATED", open);
            action.doAction("ewin_omnichannel_core.action_setup_wizard", {
                additionalContext: { setup_codes: codes },
                onClose: (info) => {
                    if (!info || !info.noReload) {
                        action.doAction({ type: "ir.actions.client", tag: "reload" });
                    }
                },
            });
        };
        env.bus.addEventListener("ACTION_MANAGER:UI-UPDATED", open);
    },
};

registry.category("services").add("omni_setup_resume", omniSetupResumeService);
