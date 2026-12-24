"""Editorial metadata layered on top of the source manual.

Everything factual (syntax, descriptions, notes, examples) is extracted from
the Markdown manual by build.py.  This file only adds navigation, labels,
search synonyms and condensed safety reminders drawn from the same manual.
"""

RISK_LABELS = {
    "read": "只读",
    "write": "写操作",
    "high": "高风险写操作",
    "critical": "极高风险写操作",
    "mixed": "读写混合 · 高危",
    "legacy": "只读 · 老版本",
}

GROUPS = [
    ("service", "服务、组件与实例配置"),
    ("host", "角色、主机与实例操作"),
    ("hostcfg", "hostcfg 配置组"),
    ("network", "网络平面、集群与 POD"),
    ("commit", "提交与下发"),
    ("version", "版本与软件包"),
]


def _entry(risk, group, keywords, commit=False, warning="", info="", related=None):
    return {
        "risk": risk,
        "group": group,
        "commit": commit,
        "keywords": keywords,
        "warning": " ".join(warning.split()),
        "info": " ".join(info.split()),
        "related": related or [],
    }


COMMAND_META = {
    # ── 服务、组件与实例配置 ──────────────────────────────────────────────
    "cps service-list": _entry(
        "read", "service",
        "服务列表 查服务 服务名称 service list 顶层服务 nova neutron cinder",
        related=["cps service-show", "cps template-list"],
    ),
    "cps service-show": _entry(
        "read", "service",
        "服务详情 查服务详情 服务包含的组件 service show 查服务",
        related=["cps service-list", "cps template-list"],
    ),
    "cps service-update": _entry(
        "write", "service",
        "更新服务 修改服务信息 服务定义 低频",
        commit=True,
        warning="写操作，低频且不能自创参数；只在正式指导要求时使用。变更前先查询原值，并按对应版本文档执行。",
        related=["cps service-list", "cps service-show"],
    ),
    "cps template-list": _entry(
        "read", "service",
        "组件列表 模板列表 查组件 查模板 有哪些组件 service 下的组件 template list",
        related=["cps template-show", "cps template-instance-list", "cps service-list"],
    ),
    "cps template-show": _entry(
        "read", "service",
        "组件模板详情 组件详情 模板详情 包名 pkgname insnum masternum hamode componenttype 查模板",
        related=["cps template-list", "cps template-instance-list"],
    ),
    "cps template-update": _entry(
        "write", "service",
        "更新组件模板 修改模板信息 更新组件信息 低频",
        commit=True,
        warning="写操作，低频。它不是改参数的首选；改组件配置应使用 template-params-update。不要自创参数，按对应版本文档执行。",
        related=["cps template-show", "cps template-params-update"],
    ),
    "cps template-instance-list": _entry(
        "read", "service",
        "组件实例列表 查询实例 实例状态 active standby fault unknown runsonhost omip instanceid 巡检 排障 实例",
        related=["cps template-instance-show", "cps host-template-instance-list", "cps host-show"],
    ),
    "cps template-instance-show": _entry(
        "read", "service",
        "实例详情 单个实例 查看单个模板实例 组件实例详情",
        info="这是 list 的单实例版本，低频使用；完整位置参数以本机 cps template-instance-show --help 为准。",
        related=["cps template-instance-list", "cps host-template-instance-list"],
    ),
    "cps template-params-list": _entry(
        "read", "service",
        "配置项列表 列出配置项 列出参数 查询有哪些参数 标准配置列表",
        related=["cps template-params-show", "cps template-params-update"],
    ),
    "cps template-params-show": _entry(
        "read", "service",
        "标准配置 查看配置 查询配置 配置项 参数 key value 集群 cluster 查看标准配置项",
        related=["cps template-params-list", "cps template-params-update", "cps template-ext-params-show"],
    ),
    "cps template-params-update": _entry(
        "write", "service",
        "修改配置 更新配置 改配置 标准配置 修改参数 更新标准配置项 参数 key value cluster",
        commit=True,
        warning="写操作。修改前先用 show 记录原值，确认 KEY 拼写、旧值、格式与适用版本；新值含空格、引号、JSON 时按手册整段加单引号。多个参数的写法跨版本可能不同，建议一次改一个键值，提交后回查；必要时按文档重启组件。",
        related=["cps template-params-show", "cps template-ext-params-update", "cps commit"],
    ),
    "cps template-ext-params-show": _entry(
        "read", "service",
        "查询扩展配置 查看扩展配置 扩展配置项 扩展参数 ext params show property value cluster",
        info="标准配置里查不到，不等于参数不存在；可再用本条查看扩展配置。",
        related=["cps template-ext-params-add", "cps template-ext-params-update", "cps template-params-show"],
    ),
    "cps template-ext-params-add": _entry(
        "write", "service",
        "新增扩展配置 添加扩展配置 新增扩展参数 ext params add 扩展配置",
        commit=True,
        warning="写 + commit。只新增原本不存在的扩展配置项；若报“已存在”应改用 update。新增后提交并复核。",
        related=["cps template-ext-params-show", "cps template-ext-params-update", "cps template-ext-params-del"],
    ),
    "cps template-ext-params-update": _entry(
        "write", "service",
        "修改扩展配置 更新扩展配置 改扩展配置 更新扩展参数 ext params update",
        commit=True,
        warning="写 + commit。只更新已存在的扩展配置项；若报不存在，先按官方文档确认该项是否允许 add，不要反复重试。",
        related=["cps template-ext-params-show", "cps template-ext-params-add", "cps template-ext-params-del"],
    ),
    "cps template-ext-params-del": _entry(
        "write", "service",
        "删除扩展配置 删除扩展参数 删扩展配置 ext params del 不带值",
        commit=True,
        warning="写 + commit。删除扩展项可能影响功能；del 的 --parameter 只写 EXT_KEY，不带 =VALUE。务必先确认原值与官方指导。",
        related=["cps template-ext-params-show", "cps template-ext-params-update"],
    ),

    # ── 角色、主机与实例操作 ──────────────────────────────────────────────
    "cps role-list": _entry(
        "read", "host",
        "角色列表 查所有角色 查看角色 role list 角色",
        related=["cps role-show", "cps role-host-list"],
    ),
    "cps role-show": _entry(
        "read", "host",
        "角色详情 查角色详情 角色包含哪些组件模板 查角色",
        related=["cps role-list", "cps role-host-list"],
    ),
    "cps role-host-list": _entry(
        "read", "host",
        "角色部署在哪些主机 角色主机列表 查角色主机 hostid 角色到主机",
        related=["cps host-role-list", "cps role-host-add"],
    ),
    "cps host-role-list": _entry(
        "read", "host",
        "主机角色 主机上有哪些角色 反查角色 主机到角色 host role list",
        related=["cps role-host-list", "cps host-show"],
    ),
    "cps role-host-add": _entry(
        "high", "host",
        "部署角色 角色装到主机 安装角色 添加角色到主机 excepthost 角色部署",
        commit=True,
        warning="高风险写操作。变更主机角色部署可能触发组件安装、配置下发、服务重启；必须按主机替换、扩容或故障恢复的正式步骤执行，不能把语法骨架当成完整 SOP。变更后通常要等待角色同步完成，再继续下一步。",
        related=["cps role-host-delete", "cps role-host-list", "cps host-role-list", "cps commit"],
    ),
    "cps role-host-delete": _entry(
        "high", "host",
        "去部署角色 移除角色 从主机删除角色 主机角色删除",
        commit=True,
        warning="高风险写操作。从主机去部署角色可能影响现网，仅在角色同步、重建等正式场景按对应版本文档执行；随后按手册要求提交，并等待角色同步完成。",
        related=["cps role-host-add", "cps role-host-list", "cps host-role-list", "cps commit"],
    ),
    "cps role-add": _entry(
        "high", "host",
        "新增角色定义 创建角色 新增角色 templates description 造角色 角色定义",
        commit=True,
        warning="高风险写操作。role-add 是新增角色定义，不是把角色装到主机。生产上多数角色由部署/升级流程管理，属于极少手工使用的高级命令；务必按对应版本文档执行。",
        related=["cps role-update", "cps role-host-add", "cps role-list"],
    ),
    "cps role-update": _entry(
        "high", "host",
        "更新角色定义 修改角色 角色模板 描述 角色定义",
        commit=True,
        warning="高风险写操作。更新角色定义的参数随版本差异大，且极少手工使用；务必查对应版本手册。",
        related=["cps role-add", "cps role-show", "cps role-list"],
    ),
    "cps host-list": _entry(
        "read", "host",
        "主机列表 查主机 所有主机 主机状态 fault normal boardtype roles manageip omip id",
        related=["cps host-show", "cps host-role-list", "cps template-instance-list"],
    ),
    "cps host-show": _entry(
        "read", "host",
        "主机详情 查主机详情 主机信息 网络平面 存储 接口 ip vlan 排障 storage_data0",
        related=["cps host-list", "cps host-role-list", "cps host-template-instance-list"],
    ),
    "cps host-version-list": _entry(
        "read", "version",
        "服务包版本 主机版本 查主机服务包版本 版本核对 升级 驱动适配 vgpu",
        related=["cps service-package-host-set", "cps package-list", "cps service-pkg-list"],
    ),
    "cps host-template-instance-list": _entry(
        "read", "host",
        "主机组件实例 查主机上的实例 反查实例 主机部署了哪些组件实例 模板实例",
        related=["cps template-instance-list", "cps host-show", "cps host-template-instance-operate"],
    ),
    "cps host-delete": _entry(
        "critical", "host",
        "删除主机 移除主机 误接入主机 清理主机 host delete",
        commit=True,
        warning="极高风险写操作。官方用于官方指导下的“误接入主机”清理，不是替换正常故障主机的通用命令。删除前通常需先清理 hostcfg 与角色；正常故障主机替换请走标准替换流程。",
        related=["cps host-list", "cps role-host-delete", "cps hostcfg-host-delete"],
    ),
    "cps hostid-mac-list": _entry(
        "read", "host",
        "查询MAC mac列表 映射 hostid mac 主机掉电 获取不到IP 网络异常 PXE 永久MAC",
        related=["cps hostid-mac-add", "cps hostid-mac-update", "cps host-show"],
    ),
    "cps hostid-mac-add": _entry(
        "write", "host",
        "新增MAC 新增映射 hostid mac add PXE 永久MAC 网络异常",
        commit=True,
        warning="写 + commit。MAC 必须是现场确认过的 PXE/对应网卡永久 MAC，不要凭猜测填写；写后仍要检查主机网络恢复情况。只用于官方确认的 hostid-MAC 映射问题。",
        related=["cps hostid-mac-list", "cps hostid-mac-update", "cps commit"],
    ),
    "cps hostid-mac-update": _entry(
        "write", "host",
        "更新MAC 修正MAC 更新映射 hostid mac update 永久MAC 网络异常",
        commit=True,
        warning="写 + commit。MAC 必须是现场确认过的 PXE/对应网卡永久 MAC，不要凭猜测填写；写后仍要检查主机网络恢复情况。只用于官方确认的 hostid-MAC 映射问题。",
        related=["cps hostid-mac-list", "cps hostid-mac-add", "cps commit"],
    ),
    "cps host-template-instance-operate": _entry(
        "mixed", "host",
        "启停 启动 停止 重启 stop start swap 倒换 runtimequery 实时状态 组件实例操作 主备倒换 不带host全量 全量操作",
        warning="高危混用命令。不带 --host 默认作用于部署了该组件的所有主机；stop / swap 会影响现网业务。请先查 template-instance-list，再显式带上确认过的 HOST_ID。不要假设存在 restart，公开文档通常用先 stop 再 start 实现重启；swap 是主备倒换，不是普通重启。",
        related=["cps template-instance-list", "cps host-list", "cps host-template-instance-list"],
    ),
    "cps hostcfg-list": _entry(
        "read", "hostcfg",
        "配置组列表 规则列表 查询hostcfg 网络组 存储规则 内核参数 资源隔离组 type name hosts metadata 查看主机配置规则",
        related=["cps hostcfg-show", "cps hostcfg-add", "cps hostcfg-host-add"],
    ),
    "cps hostcfg-show": _entry(
        "read", "hostcfg",
        "配置组详情 规则详情 查询hostcfg 查看规则 item items 修改前备份",
        related=["cps hostcfg-list", "cps hostcfg-item-update"],
    ),
    "cps hostcfg-add": _entry(
        "high", "hostcfg",
        "新增配置组 新增规则 新建规则 copy-from 复制规则 hostcfg add",
        commit=True,
        warning="高风险写操作。hostcfg 规则直接影响主机网络、磁盘分区或 LVM，错误配置可能导致节点网络中断、磁盘不可用、服务无法启动。仅按扩容、替换、故障恢复等正式流程执行；名称与前缀按官方要求，不能把示例当完整 SOP。",
        related=["cps hostcfg-list", "cps hostcfg-show", "cps hostcfg-host-add", "cps commit"],
    ),
    "cps hostcfg-host-add": _entry(
        "high", "hostcfg",
        "主机加入配置组 绑定主机 入组 hostcfg host add 多个hostid 网络组 存储组",
        commit=True,
        warning="高风险写操作。把主机加入配置组会使其应用对应网络、存储或内核规则，可能影响节点与现网；名称、hostid 与适用流程必须按对应版本文档确认，提交后回查并遵循完整 SOP。",
        related=["cps hostcfg-host-delete", "cps hostcfg-list", "cps hostcfg-show", "cps commit"],
    ),
    "cps hostcfg-host-delete": _entry(
        "high", "hostcfg",
        "主机移出配置组 解绑主机 移除主机 hostcfg host delete 从配置组移除",
        commit=True,
        warning="高风险写操作。主机替换、清理等解绑操作可能改变网络、存储或内核配置，错误操作可能导致节点网络中断、磁盘不可用或服务无法启动；仅按对应版本正式流程执行并提交，后续可能还需同步或重启组件。",
        related=["cps hostcfg-host-add", "cps hostcfg-show", "cps hostcfg-list", "cps commit"],
    ),
    "cps hostcfg-item-add": _entry(
        "high", "hostcfg",
        "新增规则项 加规则项 lvm-vg 卷组 分区 sysintfnwmapping 网络映射 网卡 item add",
        commit=True,
        warning="高风险写操作。hostcfg 规则直接决定主机网络、磁盘分区与 LVM，错误修改可能导致节点网络中断、磁盘不可用、服务无法启动。本页语法是手册中的真实示例，字段、顺序与可用组合以版本手册为准；只按正式扩容、替换或故障恢复流程执行。",
        related=["cps hostcfg-show", "cps hostcfg-item-update", "cps hostcfg-item-delete", "cps commit"],
    ),
    "cps hostcfg-item-update": _entry(
        "high", "hostcfg",
        "更新规则项 修改规则项 改规则项 调整逻辑卷大小 网卡 仲裁 arbitration logical-volume nic item update",
        commit=True,
        warning="高风险写操作。hostcfg 规则直接决定主机网络、磁盘分区与 LVM，错误修改可能导致节点网络中断、磁盘不可用、服务无法启动。本页语法是手册示例，字段与顺序以版本手册为准；某些操作并非 commit 就结束，还可能要按 SOP 做 UI 同步、清理旧分组、检查磁盘或重启组件。",
        related=["cps hostcfg-show", "cps hostcfg-item-add", "cps hostcfg-item-delete", "cps commit"],
    ),
    "cps hostcfg-item-delete": _entry(
        "high", "hostcfg",
        "删除规则项 删规则项 移除网卡 删除逻辑卷 nic logical-volume item delete",
        commit=True,
        warning="高风险写操作。删除 hostcfg 规则项可能影响主机网络、磁盘或服务；错误修改可能导致节点网络中断、磁盘不可用、服务无法启动。删除前备份回显、确认影响范围，只按对应版本的完整 SOP 执行。",
        related=["cps hostcfg-show", "cps hostcfg-item-add", "cps hostcfg-item-update", "cps commit"],
    ),

    # ── 网络平面、集群与 POD ──────────────────────────────────────────────
    "cps network-list": _entry(
        "read", "network",
        "网络平面 网络列表 查网络 查看所有网络 ip池 segment segment_id vlan subnet gateway ippool hostcfg host_routes storage_data0 tunnel_bearing",
        related=["cps network-update", "cps hostcfg-list", "cps host-show"],
    ),
    "cps network-update": _entry(
        "critical", "network",
        "修改网络平面 更新网络平面 修改IP池 ip-pool 更新hostcfg segment-id vlan 网络变更",
        commit=True,
        warning="极高风险写操作。network-update 属于底层网络配置，误改可能导致底座网络不通。仅在官方网络/存储变更步骤中执行；--hostcfg、IP 范围等值必须从现场规划、回显与正式文档确认，之后按步骤提交并验证。",
        related=["cps network-list", "cps hostcfg-list", "cps cluster-list", "cps commit"],
    ),
    "cps cluster-list": _entry(
        "read", "network",
        "集群列表 管理集群 查集群 查看集群 网元虚拟机 template-params cluster",
        related=["cps pod-list", "cps template-params-show", "cps network-list"],
    ),
    "cps pod-list": _entry(
        "read", "network",
        "POD区域 POD zone 查看POD 查pod 云原生 global zone primary pod list",
        related=["cps-pod-role-get", "cps cluster-list", "cps template-instance-list"],
    ),
    "cps-pod-role-get": _entry(
        "read", "network",
        "解析POD角色 解析组件名 pod helper role component 实际服务名 模板名 不是cps子命令",
        info="注意：cps-pod-role-get 不是 cps 的子命令，而是配套 helper。按 ENS 等 POD 化服务维护指南使用；通常先用它解析出实际服务/模板名，再填入 cps template-instance-list。",
        related=["cps pod-list", "cps template-instance-list"],
    ),

    # ── 提交与下发 ────────────────────────────────────────────────────────
    "cps commit": _entry(
        "write", "commit",
        "提交 下发 暂存配置 生效 cps commit 确认 变更 同步",
        warning="写操作，但不是重启命令。cps commit 提交/下发通过 update、add、del、hostcfg-*、role-* 等产生的暂存配置；提交后要等待同步并回查，必要时按文档重启组件。它不清理失败残留，也不替代变更后的业务验证；只读查询无需也不应随意 commit。",
        related=["cps template-params-update", "cps network-update", "cps hostcfg-item-update"],
    ),

    # ── 版本与软件包 ──────────────────────────────────────────────────────
    "cps package-list": _entry(
        "legacy", "version",
        "软件包列表 已导入软件包 查看当前导入的软件包 package list 老版本 FusionCloud",
        info="手册提示：这条命令见于较老的 FusionCloud 文档，新版本是否存在以现场 cps --help 为准，不建议当作 HCS 8.x 的常规巡检命令。",
        related=["cps service-pkg-list", "cps host-version-list"],
    ),
    "cps service-pkg-list": _entry(
        "legacy", "version",
        "服务包版本 框架版本 查服务包 查版本 service pkg list 老版本 升级排障",
        info="手册提示：这条命令在老版本文档中可见，新版本可能已经改名；现场是否存在以 cps --help 为准。",
        related=["cps package-list", "cps host-version-list"],
    ),
    "cps service-package-host-set": _entry(
        "write", "version",
        "设置服务包版本 主机绑定版本 vGPU驱动版本 驱动适配 package key version NVIDIA T4 服务包",
        warning="写操作。包名与版本值必须按对应版本的官方文档原样填写，不能照抄本手册的示例占位符；仅在升级、驱动适配等正式流程中使用，具体提交/生效方式以对应版本流程为准。",
        related=["cps host-version-list", "cps package-list", "cps service-pkg-list"],
    ),
}
