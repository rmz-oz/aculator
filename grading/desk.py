"""What the head's assistant says before anybody asks (desk.js); its answers come from agent.look."""

from django.utils.translation import gettext as _
from django.utils.translation import ngettext


def desk(user, department):
    low = [row for row in department["rows"] if row["below"]]
    below = [row["po"].code for row in low]
    if below:
        state = ngettext("%(codes)s is below the target of %(target)s.", "%(codes)s are below the target of %(target)s.", len(below)) % {
            "codes": ", ".join(f"{row['po'].code} {row['name']}".strip() for row in low), "target": department["target"]}
    else:
        state = _("Every outcome that is measured has reached the target of %(target)s.") % {"target": department["target"]}
    return {"below": below, "words": {
        "hello": _("Hello, {name}").replace("{name}", user.first_name or user.username), "here": _("Here it is"), "state": state,
        "display": ngettext("%(n)s outcome low", "%(n)s outcomes low", len(below)) % {"n": len(below)} if below else _("All on target"),
        "hints": ([_("Why is {code} low?").replace("{code}", below[0])] if below else []) + [_("Which outcomes are not measured?"), _("What should we do first?")],
        "hint_icons": (["ask"] if below else []) + ["eye", "check"],
        "looks": [["outcomes", _("Which outcomes does it support?")], ["summary", _("Summarize it")]],
        "you": _("You asked"), "saved": _("Saved. It is on the list now."), "see": _("Show me"), "thinking": _("We are thinking"), "looking": _("We are looking at it"), "hmm": _("Let me think"), "back": _("Back"), "leave": _("Not now"), "oops": _("Oh no"),
        "drop_here": _("Drop it here"), "drop_photo": _("Drop the photo"), "drop_pdf": _("Drop the PDF"), "drop_n": _("Drop the {n} files"), "drop_rest": _("We will take it from there"), "got_it": _("Got it"), "what_with_it": _("What shall we do with it?"), "not_kept": _("The file goes to an outside service to be read. It is not kept here."),
        "ask_file": _("Or type your question about it"), "only_pictures": _("We can read a photo or a PDF."), "one_file": _("Drop these one at a time."),
        "no_picture": _("The picture could not be opened."), "failed": _("We cannot answer that right now."),
    }}
