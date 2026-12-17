import DefaultTheme from "vitepress/theme"
import ChatExample from "./components/ChatExample.vue"
import CliCommandList from "./components/CliCommandList.vue"
import CommandUsage from "./components/CommandUsage.vue"
import DocMetric from "./components/DocMetric.vue"
import FactList from "./components/FactList.vue"
import ModuleMeta from "./components/ModuleMeta.vue"
import NoticeBox from "./components/NoticeBox.vue"
import ApiCatalog from "./components/ApiCatalog.vue"
import PackageCatalog from "./components/PackageCatalog.vue"
import PackageDependencies from "./components/PackageDependencies.vue"
import SupportedLanguages from "./components/SupportedLanguages.vue"
import ModuleAlias from "./components/ModuleAlias.vue"
import ModuleConfig from "./components/ModuleConfig.vue"
import ModuleConfigFields from "./components/ModuleConfigFields.vue"
import ModuleData from "./components/ModuleData.vue"
import AdapterCapabilities from "./components/AdapterCapabilities.vue"
import CliCommandOptions from "./components/CliCommandOptions.vue"
import PixelPreview from "./components/PixelPreview.vue"
import "./custom.css"

export default {
  extends: DefaultTheme,
  enhanceApp({ app }) {
    app.component("ModuleMeta", ModuleMeta)
    app.component("NoticeBox", NoticeBox)
    app.component("ApiCatalog", ApiCatalog)
    app.component("PackageDependencies", PackageDependencies)
    app.component("SupportedLanguages", SupportedLanguages)
    app.component("CommandUsage", CommandUsage)
    app.component("ChatExample", ChatExample)
    app.component("ModuleAlias", ModuleAlias)
    app.component("ModuleConfig", ModuleConfig)
    app.component("ModuleConfigFields", ModuleConfigFields)
    app.component("ModuleData", ModuleData)
    app.component("AdapterCapabilities", AdapterCapabilities)
    app.component("CliCommandOptions", CliCommandOptions)
    app.component("DocMetric", DocMetric)
    app.component("PackageCatalog", PackageCatalog)
    app.component("CliCommandList", CliCommandList)
    app.component("FactList", FactList)
    app.component("PixelPreview", PixelPreview)
  },
}
