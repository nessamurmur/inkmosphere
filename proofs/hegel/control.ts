import {always} from "@antithesishq/bombadil"
import {actions, extract} from "@antithesishq/bombadil/browser"
export const wait = actions(() => ["Wait"])
const loaded = extract(({document}) => document.title.endsWith(" · Inkmosphere"))
export const mustFailWhenReady = always(() => !loaded.current)
