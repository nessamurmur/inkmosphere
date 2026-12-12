// Negative control, never part of the passing specification. The editable
// sample contains ink and the test must detect that the sheet has opened.
import {always} from "@antithesishq/bombadil"
import {actions, extract} from "@antithesishq/bombadil/browser"
export const wait = actions(() => ["Wait"])
const loaded = extract(({document}) => document.title.endsWith(" · Inkmosphere"))
export const mustFailWhenReady = always(() => !loaded.current)
