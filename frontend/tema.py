"""Paletas y estilos (CSS) del modo claro y del modo oscuro."""

from string import Template

PALETAS = {
    "claro": {
        "bg": "#F3F5F9", "card": "#FFFFFF", "sidebar": "#FFFFFF", "input": "#FFFFFF",
        "text": "#0B2545", "muted": "#5B6B8C", "border": "#DDE3EE", "grid": "#E6EAF2",
        "hover": "#EEF3FB", "accent": "#1B6EF3", "on_accent": "#FFFFFF",
        "positivo": "#0E9F6E", "negativo": "#D92D20", "historico": "#9AA9C6",
        "escala": [[0, "#E4EEFE"], [0.5, "#6AA2F7"], [1, "#12399B"]],
    },
    "oscuro": {
        "bg": "#0A1222", "card": "#121C31", "sidebar": "#0E1830", "input": "#18233D",
        "text": "#E8EEF9", "muted": "#9FB0CC", "border": "#243350", "grid": "#22324F",
        "hover": "#1D2C4C", "accent": "#4C8DFF", "on_accent": "#0A1222",
        "positivo": "#34D399", "negativo": "#F87171", "historico": "#5C6F94",
        "escala": [[0, "#172A52"], [0.5, "#3B73D9"], [1, "#A9CBFF"]],
    },
}

# Colores por tipología: se ven bien sobre fondo claro y oscuro.
CATEGORICOS = ["#4C8DFF", "#F59E0B", "#10B981", "#EF4444", "#8B5CF6",
               "#06B6D4", "#EC4899", "#84CC16", "#F97316", "#94A3B8"]

_CSS = Template("""
<style>
  .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {background: $bg; color: $text;}
  [data-testid="stHeader"] {background: transparent; pointer-events: none;}
  [data-testid="stHeader"] > * {pointer-events: auto;}
  [data-testid="stToolbar"] {right: .5rem;}
  [data-testid="stSidebar"], [data-testid="stSidebar"] > div:first-child {background: $sidebar;}
  [data-testid="stSidebar"] {border-right: 1px solid $border;}
  .block-container {padding-top: 1.3rem; padding-bottom: 1rem; max-width: 1500px;}

  /* textos */
  h1, h2, h3, h4, h5, h6, .stMarkdown, .stMarkdown p, label, [data-testid="stWidgetLabel"] p,
  [data-testid="stSidebar"] p, [data-testid="stToggle"] p {color: $text;}
  [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {color: $text !important;}
  [data-testid="stCaptionContainer"], .stCaption, small {color: $muted !important;}
  .stMarkdown p.titulo {font-size: 1.75rem; font-weight: 700; color: $text; margin: 0;}
  .stMarkdown p.sub {color: $muted; margin: 0 0 .6rem 0;}
  .stMarkdown p.ctitulo {font-weight: 600; color: $text; margin: 0 0 .2rem 0;}
  .stMarkdown p.cnota {color: $muted; font-size: .82rem; margin: 0;}

  /* tarjetas de indicadores (st.metric) */
  [data-testid="stMetric"] {background: $card; border: 1px solid $border; border-radius: 12px;
                            padding: 14px 16px; height: 100%;}
  [data-testid="stMetricValue"], [data-testid="stMetricValue"] * {color: $text !important; font-weight: 700;}
  [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {color: $muted !important;}
  [data-testid="stMetricDelta"] {font-size: .8rem;}
  [data-testid="stMetricValue"] {font-size: 1.7rem; line-height: 1.25;}
  [data-testid="stMetricValue"], [data-testid="stMetricValue"] *, [data-testid="stMetricLabel"],
  [data-testid="stMetricLabel"] * {white-space: normal !important; overflow: visible !important;
                                   text-overflow: clip !important; overflow-wrap: anywhere;}
  [data-testid="stMetric"] {min-height: 128px;}
  .pos {color: $positivo !important;} .neg {color: $negativo !important;}

  /* gráficos dentro de tarjetas */
  [class*="st-key-card-"] {
      background: $card !important; border: 1px solid $border !important; border-radius: 12px;}
  /* Streamlit anterior: la caja es el contenedor exterior y el interior queda sin borde */
  [data-testid="stVerticalBlockBorderWrapper"]:has(> [class*="st-key-card-"]) {
      background: $card !important; border: 1px solid $border !important; border-radius: 12px;}
  [data-testid="stVerticalBlockBorderWrapper"] > [class*="st-key-card-"] {
      background: transparent !important; border: none !important; border-radius: 0;}

  /* pestañas (Streamlit reciente y anterior) */
  [data-testid="stTab"] p {color: $muted !important; font-weight: 500;}
  [data-testid="stTab"][aria-selected="true"] p {color: $accent !important; font-weight: 600;}
  .react-aria-SelectionIndicator {background: $accent !important;}
  button[data-baseweb="tab"] p {color: $muted; font-weight: 500;}
  button[data-baseweb="tab"][aria-selected="true"] p {color: $accent; font-weight: 600;}
  [data-baseweb="tab-highlight"] {background-color: $accent !important;}
  [data-baseweb="tab-border"] {background-color: $border !important;}

  /* filtros: Streamlit reciente (react-aria) */
  [data-testid="stSelectbox"] [role="group"], [data-testid="stMultiSelect"] [role="group"] {
      background: $input !important; border-color: $border !important;}
  [data-testid="stSelectbox"] input, [data-testid="stMultiSelect"] input {color: $text !important;}
  [data-testid="stSelectbox"] input::placeholder, [data-testid="stMultiSelect"] input::placeholder {
      color: $muted !important; opacity: 1;}
  [data-testid="stSelectbox"] svg, [data-testid="stMultiSelect"] svg {color: $muted; fill: $muted;}
  [data-testid$="VirtualDropdown"], [data-testid$="VirtualDropdown"] [role="listbox"] {
      background: $input !important; color: $text !important;}
  [role="listbox"] [role="option"], [role="listbox"] [role="option"] * {color: $text !important;}
  [role="listbox"] [role="option"]:hover, [role="listbox"] [role="option"][data-focused="true"],
  [role="listbox"] [role="option"][aria-selected="true"] {background: $hover !important;}
  /* filtros: Streamlit anterior (BaseWeb) */
  [data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-baseweb="base-input"] {
      background: $input !important; border-color: $border !important; color: $text !important;}
  [data-baseweb="select"] span, [data-baseweb="select"] div, [data-baseweb="select"] input,
  [data-baseweb="select"] svg {color: $text !important; fill: $muted;}
  [data-baseweb="tag"] {background: $accent !important;}
  [data-baseweb="tag"] span, [data-baseweb="tag"] svg {color: $on_accent !important; fill: $on_accent !important;}
  [data-baseweb="popover"], [data-baseweb="popover"] > div, [data-baseweb="menu"], ul[role="listbox"] {
      background: $input !important; color: $text !important;}
  li[role="option"], li[role="option"] div, li[role="option"] span {color: $text !important;}
  li[role="option"]:hover, li[aria-selected="true"] {background: $hover !important;}
  [data-testid="stSlider"] [role="slider"] {background: $accent !important; border-color: $accent !important;}
  [data-testid="stSliderThumbValue"], [data-testid="stSliderTickBarMin"], [data-testid="stSliderTickBarMax"] {
      color: $text !important;}

  /* botones y alertas */
  [data-testid="stBaseButton-secondary"], [data-testid="stBaseLinkButton-secondary"] {
      background: $card !important; color: $text !important; border: 1px solid $border !important;}
  [data-testid="stBaseButton-secondary"] p {color: $text !important;}
  [data-testid="stDownloadButton"] button {background: $card !important; color: $text !important;
      border: 1px solid $border !important;}
  [data-testid="stDownloadButton"] button p {color: $text !important;}
  [data-testid="stSidebar"] [data-testid="stRadio"] label p {color: $text !important;}
  [data-testid="stDataFrame"] {border: 1px solid $border; border-radius: 8px;}
  [data-testid="stAlert"] {background: $card; border: 1px solid $border; color: $text;}
  [data-testid="stAlert"] p {color: $text !important;}

  /* botón principal */
  [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
      background: $accent !important; border: 1px solid $accent !important; color: $on_accent !important;}
  [data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primaryFormSubmit"] p {
      color: $on_accent !important; font-weight: 600;}

  /* campos de texto (Streamlit reciente y anterior) */
  [data-testid="stTextInput"] [role="group"], [data-testid="stTextInput"] [data-baseweb="input"],
  [data-testid="stTextInput"] [data-baseweb="base-input"], [data-testid="stTextInputRootElement"] {
      background: $input !important; border-color: $border !important;}
  [data-testid="stTextInput"] input {background: transparent !important; color: $text !important;
      -webkit-text-fill-color: $text;}
  [data-testid="stTextInput"] input::placeholder {color: $muted !important; opacity: 1;
      -webkit-text-fill-color: $muted;}
  [data-testid="stTextInput"] button, [data-testid="stTextInput"] svg {color: $muted !important; fill: $muted;}
  [data-testid="stCheckbox"] p {color: $text !important;}
  [data-testid="stForm"] {border: none !important; padding: 0 !important; background: transparent !important;}

  /* pantalla de inicio de sesión */
  .login-logo {font-size: 2.6rem; text-align: center; line-height: 1.1; margin-top: .4rem;}
  .stMarkdown p.login-titulo {font-size: 1.5rem; font-weight: 700; text-align: center; color: $text; margin: .2rem 0 0 0;}
  .stMarkdown p.login-sub {text-align: center; color: $muted; margin: 0 0 1rem 0;}
  .stMarkdown p.login-ayuda {text-align: center; color: $muted; font-size: .82rem; margin: .8rem 0 .2rem 0;}
  .stMarkdown p.login-pie {text-align: center; color: $muted; font-size: .8rem; margin-top: .8rem;}
  [class*="st-key-card-login"] {padding: 1.2rem 1.4rem 1.6rem 1.4rem;}
  [class*="st-key-card-login"] h1 {font-size: 1.45rem; font-weight: 700; text-align: center; color: $text;
                                   padding: .2rem 0 0 0;}

  /* tablas */
  .tabla-caja {max-height: 430px; overflow-y: auto; overflow-x: auto;}

  /* diseño adaptable (RNF 7): desde 1024x768 hasta pantallas pequeñas */
  @media (max-width: 1100px) {
    [data-testid="stMainBlockContainer"], .block-container {padding-left: 1.2rem; padding-right: 1.2rem;}
    [data-testid="stMetricValue"] {font-size: 1.35rem;}
    .titulo {font-size: 1.5rem;}
    .tbl {font-size: .8rem;}
  }
  @media (max-width: 760px) {
    [data-testid="stHorizontalBlock"] {flex-wrap: wrap;}
    [data-testid="stColumn"] {min-width: 100% !important;}
  }
  .tbl {width: 100%; border-collapse: collapse; font-size: .9rem;}
  .tbl th {color: $muted; font-weight: 600; text-align: right; padding: 6px 8px;
           border-bottom: 1px solid $border; position: sticky; top: 0; background: $card;}
  .tbl td {color: $text; text-align: right; padding: 6px 8px; border-bottom: 1px solid $border;}
  .tbl th.izq, .tbl td.izq, .tbl th:first-child, .tbl td:first-child {text-align: left;}
  .tbl tr.total td {font-weight: 700; border-top: 2px solid $border;}
</style>
""")


def css(paleta: dict) -> str:
    return _CSS.safe_substitute(paleta)
