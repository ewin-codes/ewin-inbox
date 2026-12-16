/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

/**
 * What each section of the Configuration menu is for, by model: the header of its pages shows it. A connector that
 * has a section of its own adds it here too. A function, so that the texts are read in the user's language.
 *
 * - icon: a Lucide icon of setup/icon.js
 * - create: the button that adds a record, and the title of a new one
 * - title, text: what the section is for
 * - steps: how to use it, in order; a step may carry an icon and a link {url, label}
 */
export const configSections = registry.category("omni_config_sections");

configSections.add("omnichannel.account", () => ({
    icon: "plug",
    create: _t("New connection"),
    title: _t("What connections are"),
    text: _t("A connection is one bot, number, page or mailbox your customers write to. Here you see whether it works and change its settings."),
    steps: [
        { text: _t("To connect a channel, open the Setup Wizard in Configuration: it leads you step by step.") },
        { text: _t("Open a connection and choose the team and the operator who get its new conversations.") },
        { text: _t("The Error state means the channel does not work: open the connection, the reason is written there.") },
    ],
}));

configSections.add("omnichannel.team", () => ({
    icon: "users",
    create: _t("New team"),
    title: _t("What teams are for"),
    text: _t("An operator sees their own conversations and those nobody has taken yet. Members of one team also see each other's conversations, so a colleague can step in. Managers see all conversations anyway."),
    steps: [
        { text: _t("Create a team, for example Sales or Support, and add its operators.") },
        { text: _t("Open a connection and set this team as its default team: new conversations of the channel will go to it.") },
        { text: _t("To hand a conversation over, change the team in it, under Customer and routing.") },
    ],
}));

configSections.add("omnichannel.tag", () => ({
    icon: "tag",
    create: _t("New tag"),
    title: _t("What tags are for"),
    text: _t("A tag says what a conversation is about: an order, a complaint, delivery. Statistics then shows how many requests each topic brings."),
    steps: [
        { text: _t("Add the topics your customers write about and give each one a color.") },
        { text: _t("In a conversation, press the plus beside the stars and choose one or more tags.") },
        { text: _t("Find conversations by tag with the filter icon over the list. Statistics shows how the requests split by tag.") },
    ],
}));

configSections.add("omnichannel.close.reason", () => ({
    icon: "circle-check-big",
    create: _t("New reason"),
    title: _t("What close reasons are for"),
    text: _t("When closing a conversation, the operator says how it ended: solved, no reply, spam. Statistics shows how often each reason comes up."),
    steps: [
        { text: _t("Turn the question on in Configuration, Settings: until then operators are not asked.") },
        { text: _t("Add your reasons here and drag them into the order operators will see.") },
        { text: _t("The operator presses Close in a conversation and picks a reason.") },
    ],
}));

configSections.add("omnichannel.template", () => ({
    icon: "message-square-text",
    create: _t("New quick reply"),
    title: _t("What quick replies are for"),
    text: _t("Ready answers to frequent questions: the address, prices, delivery terms. An operator inserts one in two clicks and edits it before sending."),
    steps: [
        { text: _t("Write the answer. {{name}} in the text turns into the customer's name.") },
        { text: _t("Choose a channel if the answer is for that channel only. Without a channel it is offered everywhere.") },
        { text: _t("In a conversation, press this button at the message field and pick an answer:"), icon: "message-square-text" },
    ],
}));

configSections.add("omnichannel.error.log", () => ({
    icon: "triangle-alert",
    title: _t("What the error log is for"),
    text: _t("Everything that went wrong while receiving or sending messages: a refused token, a customer who blocked the bot, a file that did not load."),
    steps: [
        { text: _t("Open a record: the summary says what happened, next to it are the connection and the conversation.") },
        { text: _t("If one connection repeats the same error, open that connection and check its settings.") },
        { text: _t("When you write to support, copy the technical details from the record.") },
    ],
}));
