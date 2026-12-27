"""Die 100 größten Kryptowährungen nach Marktwert laut CoinMarketCap, ohne Stablecoins. Zwölf davon stehen mit mehr Daten in rotation.py, die übrigen hier.

Beim Zusammenstellen lag jeder Börsenkurs höchstens 3 % neben dem Preis bei CoinMarketCap, damit kein gleichnamiger Coin erwischt wird.
Zeile: Kürzel | Name | Kennung bei CoinGecko | Kursquelle | Kürzel an der Börse, falls anders | Farbe | Logo bei CoinGecko
"""
STAND = "27.12.2026"
BILD = "https://coin-images.coingecko.com/coins/images/"
_TEXT = """BNB|BNB|binancecoin|spot||#f1c018|825/small/bnb-icon2_2x.png?1696501970
XRP|XRP|ripple|spot||#728299|44/small/xrp-symbol-white-128.png?1696501442
TRX|TRON|tron|spot||#eb1e3a|1094/small/photo_2026-04-13_09-59-16.png?1776048311
ZEC|Zcash|zcash|spot||#f4b728|486/small/Brandmark-Yellow_%281%29.png?1785810558
LEO|UNUS SED LEO|leo-token|gecko||#ad7e5c|8418/small/leo-token.png?1696508607
DOGE|Dogecoin|dogecoin|spot||#c3aa4b|5/small/dogecoin.png?1696501409
XMR|Monero|monero|future||#f36f27|69/small/monero_logo.png?1696501460
LINK|Chainlink|chainlink|spot||#124ff7|877/small/Chainlink_Logo_500.png?1760023405
ADA|Cardano|cardano|spot||#2e79db|975/small/cardano.png?1696502090
XLM|Stellar|stellar|spot||#bbc3ce|100/small/fmpFRHHQ_400x400.jpg?1735231350
BCH|Bitcoin Cash|bitcoin-cash|spot||#17f2b8|780/small/bitcoin-cash-circle.png?1696501932
CC|Canton|canton-network|future||#e7f28f|70468/small/Canton-Ticker_%281%29.png?1762826299
LTC|Litecoin|litecoin|spot||#718198|2/small/litecoin.png?1696501400
NEAR|NEAR Protocol|near|spot||#0efba4|10365/small/near.jpg?1696510367
UNI|Uniswap|uniswap|spot||#f514b6|12504/small/uniswap-logo.png?1720676669
XAUT|Tether Gold|tether-gold|spot||#d3b25b|10481/small/logo.png?1774627372
AVAX|Avalanche|avalanche-2|spot||#ea4445|12559/small/Avalanche_Circle_RedWhite_Trans.png?1696512369
TAO|Bittensor|bittensor|spot||#bec5d0|28452/small/ARUsPeNQ_400x400.jpeg?1696527447
GRAM|Gram, früher Toncoin|the-open-network|spot||#36a3f5|17980/small/Gram_Circular_Badge.png?1781524778
HBAR|Hedera|hedera-hashgraph|spot||#718198|3688/small/hbar.png?1696504364
SHIB|Shiba Inu|shiba-inu|spot||#fc7a0d|11939/small/shiba.png?1696511800
ENA|Ethena|ethena|spot||#718198|36530/small/ethena.png?1711701436
OKB|OKB|okb|gecko||#718198|4463/small/WeChat_Image_20220118095654.png?1696505053
CRO|Cronos|crypto-com-chain|gecko||#2bade3|7310/small/CRO.png?1794186148
VVV|Venice Token|venice-token|future||#ff430a|54023/small/VVV_Token_Transparent.png?1741856877
PEPE|Pepe|pepe|spot||#69b455|29850/small/pepe-token.jpeg?1696528776
PAXG|PAX Gold|pax-gold|spot||#ebca1f|9519/small/asset-paxg.png?1785284785
QNT|Quant|quant-network|spot||#bbc2cd|3370/small/5ZOu7brX_400x400.jpg?1696504070
PIEVERSE|Pieverse|pieverse|future||#bec5d0|68773/small/pieverse.png?1756546685
JST|JUST|just|spot||#d73232|11095/small/JUST.jpg?1696511035
M|MemeCore|memecore|future||#8c6ed4|53247/small/square-bg-transparent.png?1752637478
ASTER|Aster|aster-2|spot||#e4c19a|69040/small/_ASTER.png?1757326782
MORPHO|Morpho|morpho|spot||#2b75ff|29837/small/Morpho-token-icon.png?1726771230
SKY|Sky|sky|spot||#79a0e6|39925/small/sky.jpg?1724827980
WLD|Worldcoin|worldcoin-wld|spot||#bec5d0|31069/small/worldcoin.jpeg?1696529903
ALGO|Algorand|algorand|spot||#bec5d0|4380/small/download.png?1696504978
DOT|Polkadot|polkadot|spot||#718198|12171/small/polkadot.jpg?1766533446
BGB|Bitget Token|bitget-token|bitget||#0af1ff|11610/small/Bitget_logo.png?1736925727
ICP|Internet Computer|internet-computer|spot||#9e7786|14495/small/Internet_Computer_logo.png?1696514180
ETC|Ethereum Classic|ethereum-classic|spot||#38d23b|453/small/ethereum-classic-logo.png?1696501717
ONDO|Ondo|ondo-finance|spot||#4747c2|26580/small/ONDO.png?1696525656
ARB|Arbitrum|arbitrum|spot||#3c97cd|16547/small/arb.jpg?1721358242
JUP|Jupiter|jupiter-exchange-solana|spot||#50b9b9|34188/small/jup.png?1704266489
LIT|Lighter|lighter|future||#718198|71121/small/lighter.png?1765888098
GT|GateToken|gatechain-token|gecko||#1268ff|8183/small/200X200.png?1735246724
NIGHT|Midnight|midnight-3|spot||#718198|71015/small/midnight.png?1765193080
PI|Pi|pi-network|bitget||#976b9e|54342/small/pi_network.jpg?1739347576
MNT|Mantle|mantle|hyper||#60a992|30980/small/MNT_Token_Logo.png?1765516974
POL|Polygon, früher MATIC|polygon-ecosystem-token|spot||#7410f9|32440/small/pol.png?1759114181
RENDER|Render|render-token|spot||#ea1f22|11636/small/rndr.png?1696511529
币安人生|Binance Life|bianrensheng|spot||#c2a247|69848/small/%E5%B8%81%E5%AE%89%E4%BA%BA%E7%94%9F.png?1759839225
XDC|XDC Network|xdce-crowd-sale|bitget||#417bc8|2912/small/xdc-icon.png?1696503661
CAKE|PancakeSwap|pancakeswap-token|spot||#c58247|12632/small/pancakeswap-cake-logo_%281%29.png?1696512440
INJ|Injective|injective-protocol|spot||#5444ff|12882/small/Other_200x200.png?1738782212
ATOM|Cosmos|cosmos|spot||#696ea1|1481/small/cosmos_hub.png?1696502525
ZRO|LayerZero|layerzero|spot||#718198|28206/small/ftxG9_TJ_400x400.jpeg?1696527208
STRK|Starknet|starknet|spot||#995fab|26433/small/starknet.png?1696525507
DASH|Dash|dash|spot||#2fa3e8|19/small/dash-logo.png?1696501423
KCS|KuCoin Token|kucoin-shares|gecko||#2dddb8|1047/small/sa9z79.png?1696502152
FIL|Filecoin|filecoin|spot||#0a96ff|12817/small/filecoin.png?1696512609
BTT|BitTorrent|bittorrent|bitget||#718198|22457/small/btt_logo.png?1696521780
VET|VeChain|vechain|spot||#6447de|1167/small/VET.png?1742383283
AERO|Aero|aero|spot||#bb89b4|102179737/small/aero-token.png?1792751076
FLR|Flare|flare-networks|gecko||#e6235d|28624/small/FLR-icon200x200.png?1696527609
STX|Stacks|blockstack|spot||#ff5a19|2069/small/Stacks_Logo_png.png?1709979332
ETHFI|ether.fi|ether-fi|spot||#4647c4|35958/small/etherfi.jpeg?1710254562
NEXO|Nexo|nexo|spot||#718198|3695/small/CG-nexo-token-200x200_2x.png?1730414360
PYTH|Pyth Network|pyth-network|spot||#c0b0dd|31924/small/pyth.png?1701245725
APT|Aptos|aptos|spot||#aee3ab|26455/small/Aptos-Network-Profile-Picture_%281%29.png?1788259511
BSV|Bitcoin SV|bitcoin-cash-sv|future||#e9b62a|6799/small/BSV.png?1696507128
TRUMP|Official Trump|official-trump|spot||#ab9d6e|53746/small/trump.png?1737171561
SUN|Sun|sun-token|spot||#e7c07a|12424/small/RSFOmQ.png?1696512245
SPX6900|SPX6900|spx6900|future|SPXUSDT|#d6ad49|31401/small/centeredcoin_%281%29.png?1737048493
MON|Monad|monad|spot||#7259fd|38927/small/mon.png?1766029057
TIA|Celestia|celestia|spot||#8037f4|31967/small/tia.jpg?1696530772
SEI|Sei|sei-network|spot||#c4455e|28205/small/SEI_2x.png?1794394439
STABLE|Stable, kein Stablecoin|stable-2|future||#53b6a4|69242/small/stable-logotype-framed-square-light.png?1762753913
CRV|Curve DAO|curve-dao-token|spot||#c4ab45|12124/small/Curve.png?1696511967
VIRTUAL|Virtuals Protocol|virtual-protocol|spot||#aeded1|34057/small/LOGOMARK.png?1708356054
XTZ|Tezos|tezos|spot||#2c7df7|976/small/Tezos-logo.png?1696502091
PENGU|Pudgy Penguins|pudgy-penguins|spot||#9ab7ec|52622/small/PUDGY_PENGUINS_PENGU_PFP.png?1733809110
SENT|Sentient|sentient|spot||#fd698d|70508/small/SENTIENT-Icon-BlushForce-L.png?1762267532
BEAM|Beam|beam-2|bitget||#d67b34|32417/small/cgicon.png?1747892021
LUNC|Terra Classic|terra-luna|spot||#f8d15a|8284/small/01_LunaClassic_color.png?1696508486
KITE|Kite|kite-2|spot||#bdaf99|70426/small/KITE-ICON.png?1762328605
LDO|Lido DAO|lido-dao|spot||#a0abbb|13573/small/Lido_DAO.png?1696513326
GNO|Gnosis|gnosis|spot||#2e6bdb|662/small/logo_square_simple_300px.png?1696501854
WLFI|World Liberty Financial|world-liberty-financial|spot||#efb41a|50767/small/wlfi.png?1756438915
BONK|Bonk|bonk|spot||#f5a514|28600/small/bonk.jpg?1696527587"""


def _row(text):
    k, name, gecko, src, sym, color, image = text.split("|")
    return {"k": k, "name": name, "id": gecko, "src": src, "color": color, "image": BILD + image,
            "sym": sym or {"gecko": gecko, "hyper": k}.get(src, k + "USDT")}


COINS = [_row(x) for x in _TEXT.split("\n")]
# Die Coins aus rotation.py, eingereiht nach ihrem Platz: Kürzel -> steht hinter
HINTER = {"BTC": None, "ETH": "BTC", "SOL": "XRP", "HYPE": "TRX", "SUI": "AVAX", "AAVE": "PAXG", "PUMP": "QNT", "KAS": "ARB", "RAY": "VET", "FET": "SENT", "PENDLE": "WLFI", "WIF": "BONK"}


def ranked():
    """Alle Kürzel, größter Marktwert zuerst."""
    out = [c["k"] for c in COINS]
    for k, before in HINTER.items():
        out.insert(out.index(before) + 1 if before else 0, k)
    return out
