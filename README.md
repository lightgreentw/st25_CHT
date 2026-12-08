# Star Trek 25th Anniversary 星艦迷航記25週年紀念 正體中文化 (光碟語音加強版)
<img src=".\ST25CHT_000.png" width="80%">
  <p style="font-size: 12px;">中文字型： 獅尾德魯納黑體， 英文字型：Final Frontier Old Style</p>

**中文化字幕、資源檔等套件請進入下載頁面** 
**https://github.com/lightgreentw/st25_CHT/releases**

## 概述

本中文化是基於Star Trek: 25th Anniversary Enhanced CD-ROM版本，增加正體中文（台灣）支援，包含：
- 遊戲介面、字幕中文化
- 以對照表方式翻譯不改動遊戲原始程式
- 不支援磁片版，完全針對光碟語音加強版
- 支援GOG版
- $\color{red}{中文化不含遊戲原始檔}$

---

## 中文化相關檔案

```
st25_CHT/
├── ST25CHT.CFG                 設定檔（字型設定等）
├── ST25CHT.TRS                 主翻譯表
├── ST25CHT.SUB                 字幕檔
│
├── BDF/                        點陣字型檔
│   ├── Nightgazer-15-15px.bdf  夜照飛點陣字型15x15
│   ├── 7x14.bdf                公眾領域英文字型7x14
│   └── TW-MOE-Std-Kai-19px.bdf 教育部楷書19x19
│
└── tools/
    ├── bdf_to_czht_fnt.py      中文點陣字 BDF 轉 CZHT .fnt
    ├── bdf_to_winfnt.py        英文點陣字 BDF 轉 Windows點陣格式 .fnt
    ├── st25cht_build.py        建置主程式
    ├── ST25CHT_SUB.json        字幕維護檔
    ├── st25exe.py              解開 EXE 的 EXEPACK，插入中文 hook
    ├── cjk25.bin               中文 hook 機器碼
    ├── make_dbkey.py           用 library_zh.csv 產生 DB.KEY 與 FILEnnn.DB
    ├── make_trans.py           產生 TRS 對話檔
    ├── st25delta.py            圖片差異檔轉檔工具
    ├── st25bm.py               PCX圖檔轉換（色盤讀自遊戲內 PALETTE.PAL）
    ├── st25res.py              讀取資源檔
    ├── st25sub.py              產生 SUB 對話檔
    ├── st25lz.py               LZ格式壓縮／解壓縮
    ├── gogext.py               GOG 專用解析工具
    ├── st25_sheets.py          遊戲對話、標籤、人名地名、介面文字等匯出工具
    └── audit_release.py        發布前審查工具
```

---

## 中文化的目的

1992年 Interplay 發行 Star Trek: 25th Anniversary ，雖然在台灣的Trekker都知道電影叫「星艦迷航記」影集才叫「星際爭霸戰」，而本作品在劇本設計上採取了「向原初系列（TOS）影集致敬」的策略，但第二部作品「審判儀式」透過松崗製作了超棒的正式中文版，為了尊重這個珍貴版本，這次中文化翻譯名稱就叫「星艦迷航記：25週年紀念」，當然也為系列作原本這一代沒有中文版增添中文化。

---

## 進行中文套件安裝

$\color{red}{以下提到的作業系統僅是安裝過程，遊戲仍需要在 DOS 環境執行}$

請依照下列步驟進行中文化：
- 下載中文套件安裝包 https://github.com/lightgreentw/st25_CHT/releases
- 解壓縮中文套件安裝包，並把安裝包裡的資料夾整個都放到遊戲資料夾下
- 安裝過程會使用到Python 3 (任一版 3.7 以上)
  - Windows → 到 https://www.python.org/downloads/windows/ 下載 "Windows embeddable package (64-bit)" 的 zip，
               解壓縮到本資料夾的 python\ 子資料夾，讓 python\python.exe 存在即可 (不需安裝、不需系統管理員)。
  - Linux   → 系統通常已有 python3。
  - macOS   → 第一次執行時系統可能提示安裝「開發者工具」，照指示安裝即可；或安裝 python.org 的 Python 3。
- 執行安裝批次檔/腳本
  - Windows → 雙擊 build.bat。問「Game folder」時，貼上遊戲資料夾路徑後按 Enter
  - GOG     → 雙擊 build_gog.bat
  - Linux   → ./build.sh  或  ./build.sh /路徑/遊戲資料夾(若沒有執行權限：sh build.sh)
  - macOS   → 雙擊 build.command (第一次請右鍵 → 打開)，或在終端機執行 ./build.sh
- 安裝後產生檔案
  - ST25CHT.EXE            中文版執行檔；原版 STARTREK.EXE 不會被動到，隨時可以玩原版。
                           (GOG 版請用 Launch_ST25CHT.bat，見上。)
  - patches\DB.KEY、FILEnnn.DB、DB1~3.DB     電腦資料庫替換檔 (中文清單與內文)。
  - patches\TURBO1~6.BMP、VENG9.BMP          面板替換圖片。
  - ST25CHT.CFG              中文版設定檔。
  - ST25CHT_INSTALL.LOG      安裝清單 (用來解除安裝)。請不要刪。
- $\color{red}{中文套件安裝後的執行檔仍然需要在 DOS 環境執行，例如 DOSBOX}$

---

## 遊戲中文化畫面
<table>
  <tr>
    <td align="center">
      <a href="./ST25CHT_001.png">
        <img src="./ST25CHT_001.png" alt="圖片 1" width="100%">
      </a>
    </td>
    <td align="center">
      <a href="./ST25CHT_002.png">
        <img src="./ST25CHT_002.png" alt="圖片 2" width="100%">
      </a>
    </td>
  </tr>
  <tr>
    <td align="center">
      <a href="./ST25CHT_003.png">
        <img src="./ST25CHT_003.png" alt="圖片 3" width="100%">
      </a>
    </td>
    <td align="center">
      <a href="./ST25CHT_004.png">
        <img src="./ST25CHT_004.png" alt="圖片 4" width="100%">
      </a>
    </td>
  </tr>
  <tr>
    <td align="center">
      <a href="./ST25CHT_005.png">
        <img src="./ST25CHT_005.png" alt="圖片 5" width="100%">
      </a>
    </td>
    <td align="center">
      <a href="./ST25CHT_006.png">
        <img src="./ST25CHT_006.png" alt="圖片 6" width="100%">
      </a>
    </td>
  </tr>
</table>

  - 中文字型：夜照飛點陣字型15x15、馬路口圓體、精品點陣體9x9

---

## 遊戲星圖中文化
<table>
  <tr>
    <td align="center">
      <a href="./ST25CHT_StarMap.png">
        <img src="./ST25CHT_StarMap.png" alt="星際導航圖" width="100%">
      </a>
    </td>
  </tr>
</table>

---

## 額外功能

### 片頭字幕
英文版遊戲有搭配語音片頭的寇克艦長口白並沒有搭上字幕，中文化時特別製作一個如同撥放影片掛載時序字幕的方式放上中文字幕。並且每個章節的開頭標題唱名也都配上中文字幕。

<table>
  <tr>
    <td align="center">
      <a href="./ST25CHT_SUB01.gif">
        <img src="./ST25CHT_SUB01.gif" alt="片頭口白" width="100%">
      </a>
    </td>
    <td align="center">
      <a href="./ST25CHT_SUB02.gif">
        <img src="./ST25CHT_SUB02.gif" alt="章節唱名" width="100%">
      </a>
    </td>
  </tr>
</table>

  - 章節名稱

    | 英文 | 中文 |
    |---|---|
    | Demon World | 惡魔世界 |
    | Hijacked | 劫持事件 |
    | Love's Labor Jeopardized | 陷愛旦夕 |
    | Another Fine Mess | 又一團糟 |
    | Feathered Serpent | 羽蛇神 |
    | That Old Devil Moon | 魔月當空 |
    | Vengeance | 血海深仇 |

※光碟語音加強版追加了紀念Star Trek創始人羅登貝瑞的追悼詞，也一併中文化，這就留給玩家自行發掘。

### 電腦圖書館

原始遊戲中企業號的電腦資料庫是可以查詢的，而且攻略過程也一定會用上，但圖書館資料庫查詢方式是用關鍵字輸入方式，造成中文化的困擾。
二代的中文版松崗做了一個注音輸入法可以輸入中文，算是解決了關鍵字輸入的問題。

<table>
  <tr>
    <td align="center">
      <a href="./ST25CHT_LIB01.png">
        <img src="./ST25CHT_LIB01.png" alt="原始圖書館功能" width="100%">
      </a>
    </td>
    <td align="center">
      <a href="./ST25CHT_LIB02.png">
        <img src="./ST25CHT_LIB02.png" alt="中文版注音輸入法" width="100%">
      </a>
    </td>
  </tr>
</table>

雖然這是一個推理方式的特色，不過搜尋也要範圍，如果沒有提示，要直接輸入關鍵字查詢實在很辛苦，所以想到一個比較新式的百科選單方式，甚至也可以觀察到製作團隊為遊戲準備哪些百科條目。

<table>
  <tr>
    <td align="center">
      <a href="./ST25CHT_LIB03.gif">
        <img src="./ST25CHT_LIB03.gif" alt="新增圖書館選單" width="70%">
      </a>
    </td>
</table>

### 作弊模式

  在本作品中太空作戰的場景雖然是一個有趣的特色，但難度算高，而且無法選擇難易度，尤其是最後篇章的三艘敵艦同時進攻企業號，這已經不是技巧的問題了。
  
  在cfg中開啟標籤，即可使用[F12]開啟/關閉。
  ```
  invincible_enable=1  ;啟用無敵功能
  invincible=0  ;開機就空戰無敵
  invincible_key=12  ;無敵切換鍵：1~12 = F1~F12
  ```
  - 開啟和關閉都會有提示音
  - 切換鍵開啟後主角艦可以無敵

---

## 名詞翻譯對照
### 1. 種族／勢力

| 英文 | 中文 | 備註 |
|---|---|---|
| Starfleet | 星際艦隊 |  |
| Federation / UFP | 聯邦／星際聯邦 | |
| Andorians | 安多利人 |  |
| Klingons | 克林貢人 |  |
| Kling | 克林 | 克林貢人母星 |
| Remmens | 雷曼斯人 |  |
| Romulans | 羅慕倫人 |  |
| Romulus | 羅慕勒斯 | 羅慕倫人母星 |
| Tellarites | 泰拉瑞人 |  |
| Vulcans | 瓦肯人 |  |
| Nauians | 瑙伊恩人 | 波雷斯五號的休眠文明 |
| Elasi / Elasi Pirates | 埃拉西人／埃拉西海盜 | |
| Organians | 歐格尼人 | |
| Ferengi | 費倫吉人 | |
| Orions | 獵戶座人 | |
| Vardaine | 瓦達因人／瓦達因 | 星球與種族同名 |
| Lucrs | 盧克人 | |
| Sofs | 索福人 | |
| L'Shaians | 勒沙人 | 外星船艦的建造者 |
| Hoopooin (of Seginus IV) | 胡普人（塞吉努斯四號） | |
| Aztec | 阿茲特克人 | |
| Ignaciate | 伊格納修會 | |
| Tribbles | 毛球生物 | |
| siloti / silotis | 絲洛提（生物） | |
| Acolytes of the Stars | 星辰侍從教派／星辰侍者 | |
| Krognik-demon | 克羅格尼克惡魔 | 泰拉瑞人的狼形惡魔 |
| Zamphorian pit snake | 贊弗利亞坑蛇 | |
| Rigilian python | 里吉利亞蟒蛇 | |
| Arcturian sloth-tiger | 阿克圖魯斯懶虎 | |
| Hamali tree-elephant | 哈馬利樹象 | |

### 主角群

| 英文 | 中文 | 英文暱稱 | 中文暱稱 |
|---|---|---|---|
| Kirk, James | 詹姆士 | Jim | 吉姆 |
| McCoy, Leonard | 李奧納德．麥考伊 | Bones | 老骨頭 |
| Spock | 史巴克 |  |  |
| Scott, Montgomery | 蒙哥馬利．史考特 | Scotty | 史考弟 |
| Chekov, Pavel | 帕夫．契可夫 |  |
| Sulu, Hikaru | 蘇魯 光 | | |
| Uhura, Nyota | 尼歐塔．烏胡拉 | | |
| Chapel, Christine | 克莉絲汀．查佩爾 |  |  |
| Rand, Janice | 珍妮絲．蘭德 |  |  |

### 其他角色姓名

| 英文 | 中文 | 備註 |
| --- | --- | --- |
| Andrade | 安德拉德 | 共和號副艦長，中校 |
| Anthony Cheever / Dr. Cheever | 安東尼．奇佛 / 奇佛博士 | 馬可斯博士的助手 |
| Ardea Preax | 阿迪亞．普雷克斯 | 羅慕倫百夫長 |
| Bennie | 班尼 | 少尉 |
| Bialbi | 比亞比 | 赫拉庫的最高心靈者 |
| Brittany Marata | 布蘭妮．馬拉塔 |  |
| Buchert | 布徹特 | 上尉 |
| Cadet Tyrli | 泰利學員 |  |
| Christensen | 克里斯坦森 | 上尉 |
| Chub | 丘布 | 修士 |
| David / Goliath | 大衛／歌利亞 |  |
| Daystrom, Richard | 理查．戴斯壯 |  |
| Dick Patterson | 迪克．派特森 | 共和號艦長 |
| Durn | 德恩 |  |
| Elasi Cereth | 埃拉西．塞雷斯 | |
| Everts | 艾佛茲 | 少尉 |
| Ferris | 費里斯 | 上尉 |
| Finnegan | 芬尼根 |  |
| Gandhi | 甘地 |  |
| Grisnash | 格里斯納許 | 修士 |
| Harcourt Fenton Mudd | 哈考特．芬頓．馬德 |  |
| Hildebrandt | 希爾德布蘭特 | 上尉 |
| Horatio Jones | 賀拉修．瓊斯 |  |
| Houdini | 哈利．胡迪尼 |  |
| Ies Bredell | 伊斯．布雷德 | 瓦達因防衛軍博士 |
| Kallarax | 卡拉瑞克斯 | 克林貢艦長 |
| Kandrey | 坎德雷 | 修士 |
| Kije | 基傑 | 少尉 |
| Kyle | 凱爾 | 光波輸送室士官長 |
| Marcus, Carol | 卡蘿．馬可斯 |  |
| M'lelto-jhi | 馬拉托 |  |
| Mosher | 莫瑟 | 少尉 |
| Ozymandias | 奧茲曼迪亞斯 |  |
| Preax | 普雷克斯 | 百夫長 |
| Quetzecoatl | 羽蛇神 |  |
| Robert Angiven | 羅伯特．安吉文 | 高階教長 |
| Roberts | 羅伯茲 | 修士 |
| Sarek | 沙瑞克 |  |
| Shanarda | 沙納達 |  |
| Shou | 蕭 | 少尉 |
| Simpson | 辛普森 | 船員 |
| Smith / John Smith | 史密斯／約翰．史密斯 | 上尉 |
| Stackpole | 史塔克波爾 | 上尉 |
| Stella Mudd | 史黛拉．馬德 |  |
| Stephen | 史蒂芬 | 修士 |
| Stragey | 史崔基 | 上尉 |
| Surak | 蘇拉克 |  |
| Taraz | 塔拉茲 | 尼茲拉號指揮官 |
| Tlaoxac | 特羅沙 |  |
| Vlict Kenka | 弗利克．肯卡 | 克林貢上將 |
| Weaponsmaster Brean | 武器長布里安 |  |
| Zefram Cochrane | 茲弗曼．寇克蘭 |  |

### 職稱／頭銜

| 英文 | 中文 |
|---|---|
| Ensign | 少尉 |
| Lieutenant junior grade | 中尉 |
| Lieutenant | 上尉 |
| Lieutenant Commander | 少校 |
| Commander | 中校 |
| Captain | 艦長 |
| Commodore | 准將 |
| Rear Admiral | 少將 |
| Vice Admiral | 中將 |
| Admiral | 上將 |
| First Officer | 副艦長 |
| Security Officer | 安全官 |
| Transporter Chief | 光波輸送室士官長 |
| High Prelate / Prelate | 高階教長／教長 |
| High Mentalic | 最高心靈者 |
| Centurion | 百夫長 |
| Weaponsmaster / Weapons Master | 武器長 |
| Cadet | 學員 |
| Crewman | 船員 |
| Chief Engineer | 總工程師 |
| Chief Surgeon | 首席外科醫師 |
| Science Officer | 科學官 |
| Clansman | 族人 |

### 船艦名／艦種／艦名前綴

| 英文 | 中文 | 備註 |
|---|---|---|
| SS | 民用星艦 |  |
| USS | 聯邦星艦 |  |
| Starship | 星艦 |  |
| Starbase | 星站 |  |
| Constitution Class | 憲法級 |  |
| U.S.S. Enterprise (NCC-1701) | 聯邦星艦企業號 | |
| Enterprise-2 | 企業號二號 | 瓦達因的複製艦 |
| U.S.S. Republic | 聯邦星艦共和號 | |
| U.S.S. Masada | 聯邦星艦馬薩達號 | |
| U.S.S. Farragut | 法拉格號 | |
| Nizra | 尼茲拉號 | 克林貢戰巡艦 |
| K'lirta | 克利塔號 | 克林貢旗艦 |
| Romulan Bird of Prey | 羅慕倫猛禽式戰艦 | |
| Klingon battle cruiser / heavy battle cruiser | 克林貢戰巡艦／重型戰巡艦 | |
| Elasi frigate | 埃拉西巡防艦 | |
| Scout ship | 偵察船 | |

### 船艦裝置名稱

| 英文 | 中文 |
|---|---|
| Bridge | 艦橋 |
| Engineering | 輪機室 |
| Weapons Bay / Weapons room | 武器艙／武器室 |
| Sickbay | 醫務室 |
| Auxiliary Control | 輔助指揮室 |
| Transporter Room | 光波輸送室 |
| Auxiliary Control | 輔助指揮室 |
| Torpedo | 魚雷 |
| Torpedoes | 魚雷 |
| Photon torpedo | 光子魚雷 |
| matter-antimatter reactors | 物質／反物質反應爐 |
| Tractor Beam | 牽引光束 |
| Transporters | 光波輸送器 |
| Warp Drive | 曲速引擎 |
| Computers | 電腦 |
| Impulse engines | 脈衝引擎 |
| Turbolift | 渦輪升降梯 |
| Deflector | 偏導護盾 |
| Force field | 力場 |
| Subspace | 子空間 |
| Brig | 禁閉室 |
| Viewscreen | 主螢幕 |
| Shields | 護盾 |
| Hull | 船殼 |
| Engines | 引擎 |
| Sensors | 感測器 |
| Cloaking Device | 隱形裝置 |

### 地名／場所

| 英文 | 中文 | 備註 |
|---|---|---|
| Alpha Proxima | 半人馬座阿爾法比鄰星系 | |
| ARK7 | 方舟七號 | 太空站 |
| Beta Myamid | 貝塔麥阿米 | |
| Cameron's Star | 卡麥隆之星 | |
| Chozon | 喬宗 | |
| Curalon IV | 克拉隆四號 | |
| Damocles Station | 達摩克利斯站 | |
| Digifal | 迪吉法 | |
| Easter Island | 復活節島 | |
| Glasgow | 格拉斯哥 | |
| Hades IV | 哈迪斯四號 | |
| Half Dome | 半圓頂山 | |
| Harlequin | 哈樂昆 | |
| Harrapan | 哈拉潘 | |
| Hrakkour | 赫拉庫 | |
| Proxima III | 比鄰三號星 | 阿爾法比鄰星系 |
| Proxtrey / Proxtrites | 波希翠星／波希翠人 | 比鄰三號星 |
| Idyll Mountain / Mt. Idyll | 愛朵山 | |
| Klingon Court of High Justice | 克林貢最高司法法庭 | |
| Kornephoros Life Sciences University | 科內弗羅斯生命科學大學 | |
| Neutral Zone | 中立區 | 另有羅慕倫、克林貢、歐格尼中立區 |
| New Ontario VI | 新安大略六號 | |
| Omicron Draconis | 天龍座奧米克戎星 | |
| Pegasus Science Station | 飛馬座科學站 | |
| Ryza | 萊莎 | 渡假星球 |
| Scythe | 大鐮刀／鐮刀基地 | 神名與月球基地名 |
| Seginus IV | 塞吉努斯四號 | |
| Spacedock 4 | 四號太空船塢 | |
| Starfleet Academy | 星際艦隊學院 |  |
| Terrasol | 泰拉索爾 | |
| Vandu II | 范杜二號 | |
| Zamphor | 贊弗 | |

### 專有名詞／概念/物品／裝備

| 英文 | 中文 |
|---|---|
| Stardate | 星曆 |
| Prime Directive / Primary Directive | 最高指導原則 |
| Death-grip, Vulcan | 瓦肯死亡之握 |
| Nerve Pinch, Vulcan | 瓦肯擒拿術 |
| Red Alert | 紅色警戒 |
| Yellow Alert | 黃色警戒 |
| Eugenics | 優生學 |
| Starfleet Command | 星際艦隊司令部 |
| Organian Treaty | 歐格尼條約 |
| Captain's log | 艦長日誌 |
| Landing party | 登陸小隊 |
| Shore leave | 岸上休假 |
| Warp Factor | 曲速級 |
| Command Prefix Code | 指揮前綴碼 |
| Tergen crisis | 特根危機 |
| Jolan-tru | 祝你平安(羅慕倫問候語) |
| Live long and prosper | 生生不息，繁榮昌盛 |
| Hippocratic Oath | 希波克拉底誓詞 |
| Wicked Witch of the West | 西方女巫 |
| Starfleet Citation | 星際艦隊效率獎章 |
| Patent Authority | 專利管理局 |
| Phaser | 相位槍 |
| Disruptors | 裂解槍 |
| Tricorder | 三錄儀 |
| Communicator | 通訊器 |
| Phaser Type I | 第一型相位槍 |
| Phaser rifle / hand phaser | 相位步槍／手持相位槍 |
| Phaser grenade | 相位手榴彈 |
| Molecular Saw | 分子鋸 |
| Hypodermic injector / hypo | 皮下注射器 |
| Medical Kit | 醫療包 |
| Universal Translator | 通用翻譯器 |
| Antigrav unit | 反重力裝置 |
| Multipurpose Doover | 多功能小工具 |
| Khrygellian II Basic Compound Distillator | 克里格爾二型基礎化合物萃取器 |
| Hawking Neutrino Accelerator | 霍金中微子加速器 |
| Ardak-4 / Ardak 1000 | 阿達克四型／一千型 |
| Sonambutron | 索南布特隆 |
| "Sav-a-Ship" life support generator | 「Sav-a-Ship」生命維持發電機 |
| Gomuchi-Grindrod Salvage Hatch | 古穆奇－格林德羅德打撈艙門 |
| Cochrane-500 Class Fusion drive | 科克蘭 500 型融合引擎 |
| Whyos weapon | 懷厄茲 武器 |
| Powerboosters | 能量增幅器 |
| Packed-quantum cartridges | 封裝量子彈匣 |
| M-5 computer | M-5 電腦 |
| Cradle | 生命搖籃(馬可斯博士的研究裝置) |
| Keycard | 門卡 |
| Laser drill | 雷射鑽機 |
| Integrator / neural interlink | 整合器／神經連結 |
| Record decks | 紀錄匣 |
| Hypo-Dytoxin | 低劑量迪托毒素 |
| Nugaireyn infection | 努蓋雷因感染 |
| Romulan Laughing Gas / TLTDH | 羅慕倫笑氣／TLTDH 氣體 |
| Hafnium | 鉿 |
| Vanadium-tungsten alloy | 釩鎢合金 |
| Tri-Phosphorate Silver (3KAg) | 三磷酸銀 |
| Uranium-235 | 鈾-235 |
| Saurian brandy | 爬蟲類白蘭地 |
| Romulan ale | 羅慕倫麥酒 |
| Dilithium Crystals | 二鋰晶體 |
| Runcinate Transmogrifier | 倫西納物質重塑機 |
| Comb Bit | 梳狀探頭 |
| Phaser Welder | 相位焊接器 |
| Fusion power pack | 融合電力包 |
| Mudd's Miracle De-Grimer | 馬德的神奇去污器 |
| K'trhra-C | 科切拉C | 克林貢病毒名 |
| Oroborus virus | 銜尾蛇病毒 |
| Polyberylcarbonate | 聚苯碳酸酯 |
| Tritanium / Duranium | 三鈦／杜拉鋼合金 |
| Tantalum Bi-lithium Thalo-dihydroxide | 雙氫氧化鉭鋰 |
| Neutrino | 微中子 |
| Phequedian / Phequedine | 斐奎迪亞 |
| sapphire / saphire | 藍寶石 |
| Tri-Phosphorate / Tri-phosphate Silver | 三磷酸銀 |
| Khytellian tulips | 凱泰利亞鬱金香 |
| Brandzite pod | 布蘭茲石莢果 |
| Doctis Cattails | 多克提斯香蒲 |
| Gindorian ferns | 銀多利亞蕨 |
| Phequedian moss | 斐奎迪亞苔蘚 |
| Laraxian Berries | 勒羅西恩莓果 |
| Tralxacian mushrooms | 特拉克西亞蘑菇 |
| Terran milkweed | 地球乳草 |
| Spanish Bayonette | 西班牙刺刀草 |

---

## 已知問題
  測試過官方販售光碟版及GOG版，其他版本不確定是否適用中文套件，但磁片版一定不能使用中文套件。


---

## Acknowledgements
- Interplay Productions 開發 Star Trek 25th Anniversary 
- [夜照飛點陣字型15x15](https://github.com/scott0107000/Nightgazer-Bitmap) 作者:Luke036 
- [精品點陣體9×9](https://github.com/scott0107000/BoutiqueBitmap9x9) 作者:Luke036  
- [教育部楷書](https://language.moe.gov.tw/material/info?m=9fe3fe82-8bbf-44c0-961d-873ea079e284) 作者:中華民國教育部 
- [馬路口圓體](https://github.com/max32002/maruko-gothic) 作者:max32002 
- [獅尾德魯納黑體](https://github.com/max32002/swei-del-luna-sans) 作者:max32002
- [Final Frontier Old Style] 作者:Allen R. Walden

---

## License
詳見 [LICENSE](https://github.com/lightgreentw/wc1_CHT/tree/main?tab=GPL-3.0-1-ov-file)，開發過程使用Anthropic Claude。
字型檔不在前述授權範圍內，請依各自的條款使用。
本專案為非遊戲官方的粉絲專案。

---
