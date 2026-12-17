# Mosaic Reader

在本地对规则马赛克下的中文短句做候选排序。逐字看前几名、用相邻字共同解释跨界格子，再由人或 Agent 根据语境判断哪些字值得保留。适合用自有或已授权的截图评估打码后的信息泄露。请勿把猜测当成聊天记录或身份凭证。

**支持范围**　内置配置针对 Windows 桌面微信浅色气泡、微软雅黑常规体、28.5 px 全角字距、39 px 行距，以及实测周期接近 6 px 的细粒度 Snipaste 马赛克。没有读取聊天数据库，也不连接模型或上传截图。大格子、重采样、反复压缩、字体回退和 emoji 都可能让排名失效。不同设置请先读[环境适配指南](docs/PORTING.md)。

## 五分钟试跑

Windows 10/11，建议 64 位 Python 3.11，需系统字体 msyh.ttc。在仓库根目录运行下面的 PowerShell 命令。

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
mosaic-reader build
mosaic-reader demo --out runs/png
mosaic-reader demo --quality 75 --out runs/webp
~~~

也可用 python -m mosaic_reader 替代 mosaic-reader。首次运行需要构建字库和编译数值内核。build 默认保存到用户主目录下的 .cache/mosaic-reader/directwrite_v2.npz，已存在时可跳过，明确重建用 --force。所有子命令支持 --cache FILE。字库包含系统字体支持的 U+4E00 至 U+9FFF 字形、52 个英文字母、10 个数字和 18 个全角标点，参考机器生成 21,072 个字符，每字四个横向起点。仓库提供生成器和标定参数，不分发字体或字模包。

demo 用相同种子生成四行随机汉字、已知布局和模拟马赛克。随机字没有语义。默认 seed 42，质量 0 表示 PNG，1 到 100 为有损 WebP。对照 truth.txt 检查 independent 和 visual 的命中数。模拟器与识别器共用采样假设，成绩仅供回归。单元测试可直接执行 python -m unittest discover -s tests。

## 0.2 混排与非整数网格

从旧版升级后重新安装并执行 build。v2 使用独立缓存文件，旧缓存仅能用于定宽。默认按文本区亮度跳变分别估计横、纵周期，搜索区间为 5.75 至 6.25 px，并将每条预测边界对齐到附近强跳变。JSON 的 grid.x / grid.y 给出 period 和 starts。手工 grid 或 --fixed-grid 沿用整数周期。

~~~powershell
mosaic-reader demo --mixed-sample --out runs/mixed
mosaic-reader demo --mixed-sample --quality 75 --out runs/mixed75
mosaic-reader rank input.png --mixed all --beam 8 --punctuation --out runs/recheck
~~~

默认 --mixed auto 在定宽首选出现英数或单行气泡宽度残差至少 2.5 px 时尝试变宽。若定宽结果全为中文且损失更低，auto 保留定宽读法，mixed_delta 记录混排相对定宽的损失差。短英文、自动折行和宽度恰好接近整字的混排可能漏检，可指定 all 强制尝试，off 只跑定宽。--beam 取 1 至 32，默认 6。增加搜索路径数会增加计算量，不保证更准确。暂不支持空格、英文标点、连字、emoji 和字体回退的变宽建模。

混排行 mode 为 mixed。DirectWrite 字体度量决定每个候选的推进量 advance。搜索累计浮点位置，按四分之一像素取字模，并在后续字符不再影响某列时结算该列。paths 是完成的整行路径及相对损失，可能有不同的字数。fixed_visual、independent 和 origins 留作定宽对照。混排 slots 只比较固定邻字且推进量相同的替换字，gap 为空表示没有同宽竞争项，不代表确定。--include 在混排位仅能报告同宽字。若无路径到达预计行尾，返回定宽结果。punctuation_suggestion 为单独偏移各标点的建议，不会覆盖 visual。

## 识别与复查

~~~powershell
mosaic-reader rank input.png --out runs/first --punctuation
mosaic-reader rank input.png --out runs/second --width 96 --top 24 --include "春风"
mosaic-reader rank runs/webp/sample.webp --layout runs/webp/layout.json --out runs/replay
~~~

| 参数 | 用途 |
|---|---|
| --out | 必填。重复使用目录会覆盖同名文件 |
| --width / --top | 每位独立入围数和导出数，默认 48 / 12，上限 256 |
| --include | 最多 64 个字，逐位强制入围，JSON 额外输出 included。不能据此得到整句联合分数 |
| --punctuation | 前三名含标点时在左右 2 px 内按半像素试探，保留前十个字符与偏移组合 |
| --channel | auto 按文件格式选择 PNG 绿色通道 G 或其他格式的亮度 Y。有损图转存 PNG 可试 Y |
| --sd | 归一化噪声尺度。默认 G 为 0.003，Y 为 0.009。小值对像素偏差更敏感 |
| --layout | 手工指定行，跳过气泡检测及行起点搜索 |

手工布局格式如下。坐标原点是截图左上角，每行依次为首字框 x、y、估计字数和背景类别。可加第五项指定文字总宽度（像素，不含气泡内边距），例如 [18,18,3,242,76]。估计字数用总宽度除以 28.5 再取整，至少为 1。x 允许半像素，y 必须是整数。238 指浅色接收气泡，242 指绿色发送气泡。可省略 grid 自动估计全图网格。不同网格的区域应分图处理。

~~~json
{"grid":[0,0],"lines":[[18,18,4,242],[18.5,57,3,242]]}
~~~

结果从 1 开始编号。candidates.csv 便于逐位阅读，candidates.json 供 [Agent 工作流](SKILL.md) 使用。每行含独立首选 independent、联合首选 visual、起点比较 origins 及字位 slots。定宽时对每个候选固定该字，再优化其余入围字，得到相对整行最低损失的增量。gap 为前两名之差。数值越小越接近，不能当概率，不能跨行相加估算整句可信度。标点偏移的 delta 可为负，说明换位置后拟合更好。

## 原理与边界

程序在约 6×6 的格子内取 4×4 均值，对 36 个可能的 3×3 采样位置做似然平均。相邻字共享的格子只计一次，动态规划求入围集合内的最优路径。这是经验模型，未验证软件内部实现。若正确字符没入围、渲染器不匹配或多个字打码后观测相同，优化器依然会返回首选。缺少证据时请输出 □。

所有运行结果都可能含敏感信息。使用单独的本地目录，上传 issue 前检查日志。Git 采用文件白名单，新增源码类型需同步修改 .gitignore。仅提交自行生成的非私人测试。代码采用 [MIT](LICENSE) 许可。
