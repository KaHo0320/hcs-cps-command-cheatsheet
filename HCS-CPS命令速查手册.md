# 华为云Stack（HCS）本地化部署：OpenStack CPS 命令速查手册

> **适用范围**：华为云Stack（HCS）本地化部署场景中的 FusionSphere OpenStack 底座，主要按 HCS 8.x（8.1～8.6）公开运维/维护文档整理。不同小版本、不同服务包可能增减子命令或参数，**现场以本机 `cps --help`、`cps <子命令> --help` 和对应版本的华为正式文档为准**。
>
> **整理日期**：2026-12-17
>
> **一句话理解**：`cps` 是 HCS/FusionSphere OpenStack 底座的“服务部署与组件生命周期管理”后台命令行工具，不是 `openstack cps` 子命令。它管的是“底座上有哪些服务、组件部署在哪、实例活没活、配置怎么写下去”；虚机、网络、云硬盘等云资源日常操作仍用 `nova`、`neutron`、`cinder`、`glance` 等 OpenStack 命令。

---

## 目录

1. [使用前必读：登录、鉴权与三条铁律](#1-使用前必读登录鉴权与三条铁律)
2. [概念地图：先分清 service / template / instance / role / host / hostcfg](#2-概念地图先分清-service--template--instance--role--host--hostcfg)
3. [服务、组件、实例、配置（只读为主）](#3-服务组件实例配置只读为主)
4. [角色与主机：部署关系与启停操作](#4-角色与主机部署关系与启停操作)
5. [hostcfg 配置组：网络组、存储规则、内核参数、资源隔离组等](#5-hostcfg-配置组网络组存储规则内核参数资源隔离组等)
6. [网络平面、管理集群、POD 与提交命令](#6-网络平面管理集群pod-与提交命令)
7. [版本/软件包类命令（升级、驱动适配时才会用到）](#7-版本软件包类命令升级驱动适配时才会用到)
8. [高频场景：命令怎么串起来用](#8-高频场景命令怎么串起来用)
9. [回显字段怎么读](#9-回显字段怎么读)
10. [避坑清单（强烈建议先看）](#10-避坑清单强烈建议先看)
11. [参考来源](#11-参考来源)

---

## 1. 使用前必读：登录、鉴权与三条铁律

### 1.1 登录与导入环境变量

`cps` 命令在 **FusionSphere OpenStack 控制节点**（通常是控制节点/首节点，常见登录账号为 `fsp`，部分操作按文档切 `root`）上执行。HCS 默认开启鉴权，执行 CPS 或 OpenStack 命令前一般要先导入环境变量：

```bash
source set_env
```

按提示选择鉴权方式（**不要死记序号，各版本菜单可能不同**）：

- 选择 **OpenStack 管理员（Keystone v3）鉴权**：通常可以同时执行 `openstack` 类命令和 `cps` 命令，日常巡检/排障优先用这种。
- 选择 **CPS 鉴权**：适合 FusionSphere OpenStack 部署未完成、Keystone/OpenStack 鉴权异常、只需要查底层组件状态的场景。**CPS 鉴权导入后一般只能执行 CPS 命令**，`nova list` 之类可能报错。CPS 鉴权默认用户名常见为 `cps_admin`，口令以现场版本对应《账户一览表》/密码管理为准。
- 部分版本文档还提供 Keystone v2（legacy）或 `cloud_admin` 等入口，按现场提示选。
- 若现场有“安全执行模式”要求，可按文档使用 `cpssafe` 进入受限/安全方式再执行命令；不要把口令写进脚本、命令历史或聊天记录。

> 小技巧：不确定本机支持哪些子命令、参数顺序如何，先在已导入环境的控制节点执行 `cps --help`，再执行 `cps <子命令> --help`。本文给出的是公开文档中实际出现过的常用写法。

### 1.2 三条铁律

1. **先读后写**：先 `list/show` 查清 service、template、hostid、role、cluster，再做修改；不要凭记忆拼 UUID 或参数名。
2. **改完要提交**：绝大多数 `update/add/del` 属于“暂存修改”，需要再执行 `cps commit` 才会下发；提交后等待同步，并用 `show/list` 复核。只读 `list/show` 不需要 `commit`。
3. **生产变更慎之又慎**：`role-host-delete`、`host-delete`、`hostcfg-*`、`network-update`、`template-*-update`、`host-template-instance-operate --action stop/swap` 都可能影响现网业务。**必须按对应版本的华为正式运维步骤、在变更窗口并确认备份后进行**；本文只是命令速查，不是直接照抄上生产的操作授权。

### 1.3 符号约定

| 写法 | 含义 |
|---|---|
| `<SERVICE_NAME>` | 服务名，如 `nova`、`neutron`、`cinder`、`gaussdb`、`vpc-endpoint`，从 `cps service-list` / `cps template-list` 得到 |
| `<TEMPLATE_NAME>` | 组件模板/组件类型名，如 `nova-compute`、`nova-api`、`neutron-openvswitch-agent`，从 `cps template-list --service ...` 得到 |
| `<HOST_ID>` | 主机 UUID（带连字符的 36 位 ID），从 `cps host-list`、`cps host-show`、`cps template-instance-list` 的 `runsonhost` 得到；**不是管理 IP，也不是主机名** |
| `<CLUSTER_NAME>` | CPS 管理集群名，从 `cps cluster-list` 得到，常用于网元虚拟机等集群化组件 |
| `<TYPE>` | hostcfg 类型，如 `network`、`storage`、`kernel`、`site`、`resgrp-define` 等 |
| `[...]` | 可选参数，实际是否支持以本版本为准 |
| `grep` 管道 | 管道过滤回显，不是 `cps` 自身参数；命令必须写成一行或用 `\` 续行 |

> 提示：文档 PDF 复制出来常见断词、弯引号（如 `–service`、`template- params`），实际输入必须是**英文半角连字符**和可执行参数。不同文档偶见 `template-params-*` 与 `template_params-*` 两种写法，以本机 `cps --help` 为准；本文统一写连字符形式。

---

## 2. 概念地图：先分清 service / template / instance / role / host / hostcfg

| 概念 | 看懂它需要的命令 | 说明 |
|---|---|---|
| **service（服务）** | `cps service-list`、`cps service-show` | 顶层服务分组，如 nova、neutron、cinder、glance、keystone、cps 等。一个 service 下包含多个组件模板 |
| **template（组件模板/组件类型）** | `cps template-list`、`cps template-show` | 一类可部署组件的定义，如 `nova-compute`、`nova-api`。描述里常带包名 `pkgname`、实例数 `insnum`、主节点数 `masternum`、主备模式 `hamode`、组件类型 `componenttype` |
| **template instance（组件实例）** | `cps template-instance-list`、`cps template-instance-show` | 某个组件模板在主机上真正部署出来的实例。`runsonhost` 是主机 UUID，`status` 看 active/standby/fault 等 |
| **template params（标准配置项）** | `cps template-params-show/list/update` | 某个 service 的某个 template（或某集群）下的配置键值，例如 `nova-compute` 的某些开关 |
| **ext params（扩展配置项）** | `cps template-ext-params-show/add/update/del` | 在标准模板配置之外扩展出来的键值，常见于网络/插件类组件；不少场景要先 `add` 才能 `update` |
| **host（主机）** | `cps host-list`、`cps host-show` | CPS 管理的主机，含物理机/部分管理虚拟机。字段有 `id`、`roles`、`status`、`manageip` 等 |
| **role（角色）** | `cps role-list/show`、`cps role-host-list`、`cps host-role-list` | 一组组件模板的部署集合。`role-host-add` 是把角色装到主机；`role-add` 是新增一个角色定义，**两者不是一回事** |
| **hostcfg（主机配置规则/分组）** | `cps hostcfg-list/show` | 按 `type` 分组的规则：`network` 网络组、`storage` 存储/磁盘分区规则、`kernel` 内核参数组、`site` 站点/仲裁规则、`resgrp-define` 资源隔离组等。它是“配置归组”，不是实时运行状态 |
| **network plane（网络平面）** | `cps network-list` | 底座内部网络平面定义，如 `storage_data0`、`tunnel_bearing`，关注 `segment_id`、`ippool`、`subnet`、`gateway`、`vlan`、`hostcfg` |
| **cluster（管理集群）** | `cps cluster-list` | CPS 里多实例/网元虚拟机的管理集群；查某些 `template-params-*` 时用 `--cluster` 定位 |
| **POD zone** | `cps pod-list` | 云原生/POD 化底座服务的 POD 区域；Global zone 管理的非 primary POD 等场景会用到 |

> **最容易混淆的点**
> - `service` 是分组名，`template` 是组件名，`--service` 后面先跟 service，再跟 template，例：`cps template-params-show --service nova nova-compute`。
> - 改一个组件的“下发参数”用 `template-params-update` / `template-ext-params-update`；启停/切换实例用 `host-template-instance-operate`；主机/角色增删用 `role-*` / `hostcfg-*`，三套不要混。

---

## 3. 服务、组件、实例、配置（只读为主）

### 3.1 查服务、组件模板、实例、配置

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps service-list` | 列出所有 service 的名称和功能描述，是定位服务的起点 | 只读 |
| `cps service-show <SERVICE_NAME>` | 查看某个 service 的详细信息及其包含的组件列表 | 只读 |
| `cps service-update ...` | 更新 service 信息/定义 | 写，低频且不能自创参数；只在正式指导要求时用 |
| `cps template-list [--service <SERVICE_NAME>]` | 列出组件模板。不带 `--service` 查全部；带 `--service` 只查该服务下的组件。常见回显列：service、template/组件名、说明 | 只读；最常用命令之一 |
| `cps template-show --service <SERVICE_NAME> <TEMPLATE_NAME>` | 查看某个组件模板的详细信息：包名 `pkgname`、实例个数 `insnum`、主节点数 `masternum`、主备模式 `hamode`、组件类型 `componenttype` 等 | 只读 |
| `cps template-update ...` | 更新组件/模板信息 | 写，低频；不是改参数的首选，改参数用 `template-params-update` |
| `cps template-instance-list --service <SERVICE_NAME> <TEMPLATE_NAME>` | 列出该服务该组件生成的所有实例，以及实例部署状态、所在主机 `runsonhost`、`omip` 等 | 只读；巡检/排障核心命令 |
| `cps template-instance-show --service <SERVICE_NAME> <TEMPLATE_NAME> ...` | 查看单个模板实例的详细信息（`list` 的单实例版本） | 只读；低频，完整位置参数以本机 `--help` 为准 |
| `cps template-params-list --service <SERVICE_NAME> [<TEMPLATE_NAME>]` | 列出某个服务/组件可查询的配置项列表（部分文档/版本列为 `list`） | 只读；与 `show` 类似但输出形式可能不同 |
| `cps template-params-show --service <SERVICE_NAME> <TEMPLATE_NAME> [--cluster <CLUSTER_NAME>]` | 查看该服务该组件（或某管理集群内）的配置键值；不同组件配置项各不相同，没有统一全集 | 只读；修改前先 `show` 记录原值 |
| `cps template-ext-params-show --service <SERVICE_NAME> <TEMPLATE_NAME> [--cluster <CLUSTER_NAME>]` | 查看“扩展配置项”，回显多为 `Property / Value` 表 | 只读；网络组件常用 |
| `cps hostcfg-list [--type <TYPE>]` | 查看主机配置规则组列表（type、name、hosts、metadata） | 只读；详见第 5 节 |
| `cps cluster-list` | 查看 CPS 管理集群列表 | 只读；详见第 6 节 |
| `cps network-list` | 查看所有网络平面、segment_id、IP 池、VLAN、hostcfg 等 | 只读；详见第 6 节 |
| `cps pod-list` | 查看 POD zone 列表 | 只读；详见第 6 节 |

#### 常用回显过滤示例

```bash
# 找提供 gaussdb 的服务/组件
cps template-list | grep gaussdb

# 看 nova 服务下有哪些组件
cps template-list --service nova

# 看 cinder-backup 各实例的状态与所在主机
cps template-instance-list --service cinder cinder-backup-kvm001

# 查 nova-compute 实例，只看 runsonhost 所在主机
cps template-instance-list --service nova nova-compute | grep <HOST_ID>

# 看某组件的配置，只过滤关注的配置项
cps template-params-show --service nova nova-compute | grep -i <KEYWORD>

# 看扩展配置，回显是 Property/Value 形式
cps template-ext-params-show --service neutron neutron-openvswitch-agent | grep -i <KEYWORD>

# 查带集群的网元组件配置（网元虚拟机常用）
cps template-params-show --service vpc-endpoint vpc-endpoint-dataplane --cluster <CLUSTER_NAME>
```

### 3.2 改标准配置项（写操作）

```bash
# 示例：修改某个组件的普通配置项
cps template-params-update --service <SERVICE_NAME> <TEMPLATE_NAME> \
  --parameter <KEY>=<VALUE>
cps commit

# 带管理集群的示例
cps template-params-update --service <SERVICE_NAME> <TEMPLATE_NAME> \
  --cluster <CLUSTER_NAME> --parameter <KEY>=<VALUE>
cps commit
```

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps template-params-update --service <SERVICE_NAME> <TEMPLATE_NAME> [--cluster <CLUSTER_NAME>] --parameter <KEY>=<VALUE>` | 更新指定组件的一个/多个配置项；成功后通常返回空，需要 `commit` | 写；必须确认 KEY 拼写、旧值、适用版本 |

**实操提醒**

- 新值含空格、引号、JSON、通配符时，整段用单引号包住，例如 `--parameter sso_ip_port='{"domain_name":"...","port":"..."}'`；以文档示例为准。
- 多个参数连续传、重复 `--parameter`，各版本/子命令支持方式不完全一致，建议一次改一个键值、改完 `show` 确认。
- 有些参数仅 `show` 能看到但改后不生效，原因是该参数属于扩展配置、或还需要重启组件/下发配置。先看文档，不要盲目改。
- `template-params-show` 回显含加密值/口令字段时不要外传截图。

### 3.3 改扩展配置项（写操作）

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps template-ext-params-show --service <SERVICE_NAME> <TEMPLATE_NAME> [--cluster <CLUSTER_NAME>]` | 查扩展配置项 | 只读 |
| `cps template-ext-params-add --service <SERVICE_NAME> <TEMPLATE_NAME> [--cluster <CLUSTER_NAME>] --parameter <EXT_KEY>=<VALUE>` | 新增一个原本不存在的扩展配置项 | 写 + commit |
| `cps template-ext-params-update --service <SERVICE_NAME> <TEMPLATE_NAME> [--cluster <CLUSTER_NAME>] --parameter <EXT_KEY>=<VALUE>` | 修改已存在的扩展配置项 | 写 + commit |
| `cps template-ext-params-del --service <SERVICE_NAME> <TEMPLATE_NAME> [--cluster <CLUSTER_NAME>] --parameter <EXT_KEY>` | 删除一个扩展配置项（注意 `del` 后不带 `=VALUE`） | 写 + commit；可能影响功能，慎用 |

```bash
# 典型顺序：先看，确认没有再加；新增后提交，再复核
cps template-ext-params-show --service neutron neutron-openvswitch-agent | grep -i <KEYWORD>
cps template-ext-params-add --service neutron neutron-openvswitch-agent \
  --parameter <EXT_KEY>=<VALUE>
cps commit
cps template-ext-params-show --service neutron neutron-openvswitch-agent | grep -i <KEYWORD>

# 已存在再更新
cps template-ext-params-update --service neutron neutron-openvswitch-agent \
  --parameter <EXT_KEY>=<VALUE>
cps commit
```

> 常见取舍：`template-ext-params-add` 报“已存在”就用 `update`；`update` 报不存在就说明是扩展键，先按官方文档确认是否允许 `add`，不要反复 sudo 重试。以 `show` 回显和官方步骤为准。

---

## 4. 角色与主机：部署关系与启停操作

### 4.1 角色相关：role / role-host / host-role

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps role-list` | 列出系统中所有角色（role） | 只读；可配合 `grep` 定位 |
| `cps role-show <ROLE_NAME>` | 查看指定角色的详细信息，重点是该角色包含哪些组件模板 | 只读 |
| `cps role-host-list <ROLE_NAME>` | 查询该角色部署在哪些主机上，回显主要看 `hostid` | 只读；角色 → 主机 |
| `cps host-role-list <HOST_ID>` | 查询指定主机上部署了哪些角色 | 只读；主机 → 角色；官方排障常用 |
| `cps role-host-add --host <HOST_ID> <ROLE_NAME>` | 把某个已有角色部署到指定主机上；也可用 `--excepthost` 表示“除这些主机外的其他主机” | **写/高风险**；官方示例中一次部署一个角色，多个角色逐条执行后 `cps commit` |
| `cps role-host-delete --host <HOST_ID> <ROLE_NAME>` | 从指定主机上去部署/移除该角色 | **写/高风险**；角色同步/重建等场景才按文档执行，随后 `cps commit` |
| `cps role-add --name <ROLE_NAME> [--templates <TEMPLATE_NAME> ...] [--description <TEXT>]` | 在系统中**新增一个角色定义**，`--templates` 指定该角色包含哪些组件模板 | 写/高风险；是“造角色”，不是往主机上装 |
| `cps role-update --name <ROLE_NAME> ...` | 更新角色定义（如角色包含的模板、描述等；老版本也见 `--parameter default=none --name <ROLE_NAME>` 的用法） | 写/高风险；低频，参数随版本差异大，务必查对应版本手册 |

#### 部署/去部署角色的典型写法

```bash
# 只读确认：旧主机上原来有哪些角色
cps host-role-list <OLD_HOST_ID>
cps role-host-list <ROLE_NAME>

# 去部署（从旧主机移除某个角色）—— 仅为官方指导下的典型写法
cps role-host-delete --host <OLD_HOST_ID> <ROLE_NAME>
cps commit

# 部署到新主机（每个角色一条，逐条确认）
cps role-host-add --host <NEW_HOST_ID> <ROLE_NAME>
cps commit
```

> **注意**
> - `role-host-add` 是变更主机角色部署，可能触发组件安装、配置下发、服务重启；必须按主机替换/扩容/故障恢复的正式步骤做，不能把上面的骨架当完整SOP。
> - 官方文档在角色变更后通常要求等待“角色同步完成”，再继续下一步；同步未完成前不要叠加操作。
> - `role-add`、`role-update` 属于极少手工使用的高级命令；生产上多数角色由部署/升级流程管理。

### 4.2 主机查询

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps host-list` | 列出所有被 CPS 管理的主机：`id`、`boardtype`、`roles`、`status`、`manageip`、`omip` 等 | 只读；最常用命令之一 |
| `cps host-show <HOST_ID>` | 查看某主机详细信息：角色、状态、网络平面/接口/IP/VLAN、存储等 | 只读；排障常配合 `grep` |
| `cps host-version-list --host <HOST_ID>` | 查看该主机上各服务包的版本 | 只读；升级/驱动适配/版本核对时用 |
| `cps host-template-instance-list <HOST_ID>` | 列出该主机上部署的模板实例（按主机反查运行了哪些组件实例） | 只读；管理虚拟机/网元迁移等文档常用 |
| `cps host-delete --host <HOST_ID>` | 从 CPS 中删除主机记录 | **极高风险/写**；官方用于“误接入主机”清理，**不是替换正常故障主机的通用命令**；删除前通常需先 `hostcfg-host-delete`、`role-host-delete` 等；之后 `cps commit` |

```bash
# 找 fault 主机
cps host-list | grep fault

# 查某主机 storage_data0 平面的接口、IP、网关、VLAN（常见替换场景）
cps host-show <HOST_ID> | grep storage_data0 -A 5

# 角色 - 主机互查
cps host-role-list <HOST_ID>
cps role-host-list <ROLE_NAME>

# 查主机上都有哪些模板实例
cps host-template-instance-list <HOST_ID>
```

### 4.3 hostid 与 MAC 映射（主机掉电重启/改名后网络异常的专用修复）

场景：主机掉电重启后获取不到 IP、手工同步主机配置、hostname/MAC 绑定异常。**只在官方指导确认是 hostid-MAC 映射问题时使用**。

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps hostid-mac-list` | 查看 hostid 与 PXE/管理网卡永久 MAC 的对应关系；可接 `grep` 过滤指定 hostid | 只读 |
| `cps hostid-mac-add --hostid <HOST_ID> --mac <MAC>` | 新增 hostid 与 MAC 的对应关系（映射不存在时） | 写 + commit |
| `cps hostid-mac-update --hostid <HOST_ID> --mac <MAC>` | 更新 hostid 对应的 MAC（映射存在但值不对时） | 写 + commit |

```bash
cps hostid-mac-list | grep <HOST_ID>
# 有记录但需要修正：
cps hostid-mac-update --hostid <HOST_ID> --mac <MAC>
cps commit
# 无记录需要新增：
cps hostid-mac-add --hostid <HOST_ID> --mac <MAC>
cps commit
```

> MAC 必须是现场确认过的 PXE/对应网卡永久 MAC（可先按官方排查命令查看 `cat /usr/bin/ports_info | python -mjson.tool` 等），不要凭猜测填写；写后仍要检查主机网络恢复情况。

### 4.4 组件实例启停/切换/实时状态操作

核心命令：**`cps host-template-instance-operate`**（注意不是 `template-instance-operate`）。

```bash
cps host-template-instance-operate --service <SERVICE_NAME> <TEMPLATE_NAME> \
  --action <ACTION> [--host <HOST_ID>]
```

| `--action` | 做什么 | 备注 |
|---|---|---|
| `start` | 启动指定组件实例 | 常用故障恢复动作；可带 `--host` 限定单主机 |
| `stop` | 停止指定组件实例 | 高风险，影响业务/部署；常用故障恢复动作 |
| `swap` | 主备倒换 | 仅适用于官方明确支持主备倒换的组件（如某些 gaussdb 场景），不是所有组件都能换 |
| `runtimequery` | 查询实例实时运行状态 | 只读性质，按官方文档用于核对实时状态 |

**关于 `--host`（极易踩坑）**

- 带 `--host <HOST_ID>`：只操作/查询部署在该主机上的那个组件实例。
- **不带 `--host`：默认作用于部署了该组件的所有主机**，即批量操作。官方社区说明和 `host-template-instance-operate --action start --service kafka kafka` 这类写法都体现了全量范围。千万不要为了省事漏写 `--host`。
- 在目标节点上可以用 `--host "$(cat /etc/uuid)"` 取本机 UUID，但**建议先从 `host-list` 明确 UUID 再填入**，避免在错误节点执行。

**不要假设有 `restart` 动作**：公开文档中重启组件通常用先 `--action stop`、再 `--action start` 两步实现（部分组件还要等状态变为故障/就绪再启动）。是否允许直接重启、先后顺序、等待时间按对应组件维护指南执行。

```bash
# 仅启动某主机上的 nova-compute（先确认 HOST_ID 和实例状态）
cps host-template-instance-operate --service nova nova-compute --action start --host <HOST_ID>

# 验证：等待 1 分钟左右，看 status 是否恢复 active
cps template-instance-list --service nova nova-compute

# 实时状态查询（只读）
cps host-template-instance-operate --action runtimequery --service swift swift-store

# 主备倒换示例（仅作语法参考，必须按官方排障步骤操作）
cps host-template-instance-operate --service gaussdb gaussdb --action swap
cps template-instance-list --service gaussdb gaussdb
```

> 巡检/恢复前先查 `template-instance-list`，看清哪些实例本来就不健康；只重启故障实例，不要无脑全量 stop。停止后状态可能显示 `fault`，这是官方文档中等待再启动的中间状态，不等于立即失败。

---

## 5. hostcfg 配置组：网络组、存储规则、内核参数、资源隔离组等

`hostcfg` 是 HCS 部署层对主机的配置归组/规则，**与 OpenStack 的 host aggregate（主机组）不是同一个概念**。常见 `--type`：

- `network`：网络分组（网卡/网络平面映射、网元或计算节点网络配置）
- `storage`：存储/磁盘分组（磁盘分区、LVM、逻辑卷大小等）
- `kernel`：内核参数分组
- `site`：站点/双活/仲裁相关规则
- `resgrp-define`：资源隔离组定义（如控制/计算、网元部署隔离）

### 5.1 只读查询

| 命令 | 做什么 | 备注 |
|---|---|---|
| `cps hostcfg-list [--type <TYPE>]` | 列出配置组/规则。常见列：`type`、`name`、`hosts`、`metadata` | 不带 type 查全部 |
| `cps hostcfg-show --type <TYPE> <NAME>` | 查看某条规则的详细内容（含具体 items） | 修改前后务必对比 |

```bash
cps hostcfg-list
cps hostcfg-list --type storage
cps hostcfg-list --type network | grep <HOST_ID>
cps hostcfg-list --type site
cps hostcfg-show --type storage <HOSTCFG_NAME>
cps hostcfg-show --type network <GROUP_NAME>
cps hostcfg-show --type site <SITE_RULE_NAME>
```

### 5.2 规则组和主机归属的增删（写）

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps hostcfg-add --type <TYPE> <NEW_NAME> [--copy-from <EXISTING_NAME>]` | 新增一条 hostcfg 规则/分组；常从现有规则复制（如磁盘规则），也可新建空规则后用 item 逐步配置 | **写/高风险**；名称唯一，命名前缀等按官方要求（如某些存储规则要求 `compute_group*`/`control_group*` 或 `control_` 开头） |
| `cps hostcfg-host-add --host hostid=<HOST_ID>[,<HOST_ID>...] --type <TYPE> <NAME>` | 把一台或多台主机加入某个配置组/应用某条规则；多个 hostid 用英文逗号分隔 | **写/高风险**；典型用于新主机入网组、存储组 |
| `cps hostcfg-host-delete --host hostid=<HOST_ID> --type <TYPE> <NAME>` | 把主机从某条配置规则/分组中移除 | **写/高风险**；主机替换、误接入清理等按官方步骤用 |

```bash
# 新增存储规则（从已有规则复制），命名要求以版本文档为准
cps hostcfg-add --type storage <NEW_STORAGE_RULE> --copy-from <EXISTING_RULE>
cps commit

# 新主机/新角色主机加入配置组（多个 hostid 逗号分隔）
cps hostcfg-host-add --host hostid=<HOST_ID1>,<HOST_ID2> --type storage <STORAGE_RULE>
cps commit

# 从网络组/存储组解绑某主机
cps hostcfg-host-delete --host hostid=<HOST_ID> --type network <NETWORK_GROUP>
cps commit
```

### 5.3 规则内部 item 的增删改（写，生产上尤其谨慎）

hostcfg 的 `--item` 类型很多（`nic`、`lvm-vg`、`logical-volume`、`sysintfnwmapping`、`arbitration` 等），参数随 item 不同。下面只列公开 HCS 文档中出现过的真实用法，**实际字段/顺序/可用组合以版本手册为准**。

| 命令（示例） | 做什么 |
|---|---|
| `cps hostcfg-item-add --item lvm-vg --partition-name <PARTITION> --volumegroup fsp_<VG> --type storage <HOSTCFG_NAME>` | 在存储规则中把物理分区加入 LVM 卷组（卷组名通常要求 `fsp_` 前缀） |
| `cps hostcfg-item-add --type network <GROUP> --item sysintfnwmapping --network-name <PLANE> --segment-id <ID> --interface <NIC>` | 在网络组中新增内部网络平面到接口/segment 的映射（例如 `tunnel_bearing`、`trunk1`） |
| `cps hostcfg-item-update --item logical-volume --lvname <LV_NAME> --size <SIZE> --type storage <HOSTCFG_NAME>` | 调整存储规则中逻辑卷的大小；还可在需要时带 `--volumegroup <VG>`、`--backendtype remote` 等参数 |
| `cps hostcfg-item-update --type site <SITE_NAME> --item arbitration --parameter port=""` | 修改站点规则中的仲裁项（例如解除仲裁对接时将 port 置空；重接入时按文档设回） |
| `cps hostcfg-item-update --item nic --nic <NIC_SPEC> --type network <GROUP>` | 更新网络组里网卡项定义（如 `--nic name=nic0,option=xxx,dev_id=0x0` 这类复合值；按文档原样使用） |
| `cps hostcfg-item-delete --item nic --nic-name <NIC_NAME> --type network <GROUP>` | 从网络组删除一个网卡项 |
| `cps hostcfg-item-delete --item logical-volume --lvname <LV_NAME> --type storage <HOSTCFG_NAME>` | 从存储规则删除一个逻辑卷项 |

```bash
# 改完 item 后都要提交
cps hostcfg-item-update --item logical-volume --lvname image-cache \
  --size <SIZE> --type storage <HOSTCFG_NAME>
cps commit

# 提交后再看规则是否变化
cps hostcfg-show --type storage <HOSTCFG_NAME>
```

> **hostcfg 的红线**
> - 这些规则直接决定主机网络/磁盘分区/LVM，错误修改可能导致节点网络中断、磁盘不可用、服务无法启动。**只按对应的扩容、替换、故障恢复、仲裁重对接等正式流程执行**。
> - 某些磁盘/网络分组操作不是“commit 就结束”：还可能要求在 FusionSphere OpenStack 安装部署 Web 界面同步或清理旧分组、检查 `df -h`、重启对应 client 组件等，必须照完整SOP。
> - 不确定规则名/字段时，先 `hostcfg-list` `hostcfg-show` 备份回显，再操作；不要把示例里的占位符原样粘贴。

---

## 6. 网络平面、管理集群、POD 与提交命令

### 6.1 网络平面：`network-list` / `network-update`

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps network-list` | 查看所有内部网络平面：`name`、`segment_id`、`ip`、`ippool`、`subnet`、`gateway`、`vlan`、`host_routes`、`hostcfg`、`description` 等；例如查 `storage_data0` 的 IP 池、查网络平面 `segment_id`/`hostcfg` | 只读；网络/存储替换、扩容排障第一步 |
| `cps network-update --name <PLANE_NAME> --segment-id <ID> [--ip-pool <START>-<END>] [--hostcfg <HOSTCFG_VALUE>]` | 更新网络平面属性：IP 池范围、hostcfg 等 | **极高风险/写**；仅在官方网络/存储变更步骤中执行，随后 `cps commit` |

```bash
cps network-list

# 修改某平面 IP 池范围（start-end 为起止 IP）
cps network-update --name storage_data0 --segment-id 1 --ip-pool <START_IP>-<END_IP>
cps commit

# 修改某平面的 hostcfg（示例 value 来自现场规划，不要照抄）
cps network-update --segment-id 2 --name tunnel_bearing --hostcfg '<HOSTCFG_VALUE>'
cps commit
```

> `--hostcfg` 的值在不同场景可能是多个 hostcfg 名与目标网络组名的组合（例如官方文档中的 `'BMGW001,BMGW002,group0'`），必须先从 `network-list`/`hostcfg-list` 和对应版本文档确认；`network-update` 属于底层网络配置，误改可能导致底座网络不通。

### 6.2 管理集群与 POD

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps cluster-list` | 查看 CPS 管理的集群列表（集群名、ID、CPU 架构/主机等） | 只读；用于 `template-params-* --cluster <CLUSTER_NAME>` 前定位集群 |
| `cps pod-list` | 查看 POD zone 列表；Global zone 管理的 POD 一般是名称不是 `primary` 的 POD | 只读；POD 化服务的巡检/启停辅助 |
| `cps-pod-role-get -pod <POD_NAME> -role <ROLE_NAME>` 或 `cps-pod-role-get -pod <POD_NAME> -component <COMPONENT_NAME>` | 从 POD 中解析 role/component 对应的实际服务或模板名，常被 `cps template-instance-list --service <SVC> ...` 的命令替换引用 | **不是 `cps` 子命令**，是配套 helper；按 ENS 等 POD 化服务维护指南使用 |

```bash
cps cluster-list
cps pod-list

# POD 化服务示例：先用 helper 解析出组件名，再查实例
cps template-instance-list --service <SERVICE_NAME> "$(cps-pod-role-get -pod <POD_NAME> -role <ROLE_NAME>)"
```

### 6.3 提交配置：`cps commit`

| 命令 | 做什么 | 类型/备注 |
|---|---|---|
| `cps commit` | 提交/下发通过 `update/add/del/hostcfg-*/role-*` 等产生的暂存配置变更；官方步骤中通常单列在每条/每组修改之后 | **写；不是重启命令**。提交后要等待同步并回查，必要时按文档重启组件 |

```bash
cps template-params-update --service <SERVICE_NAME> <TEMPLATE_NAME> --parameter <KEY>=<VALUE>
cps commit
cps template-params-show --service <SERVICE_NAME> <TEMPLATE_NAME> | grep <KEY>
```

> 只读查询无需也不应随意 `commit`；`commit` 只是让配置变更生效，不负责重启、不清理失败残留、不替代变更后的业务验证。

---

## 7. 版本/软件包类命令（升级、驱动适配时才会用到）

这些命令的命名和可用性跨版本差异较大，**只在升级、驱动安装/适配、版本核对等正式流程中使用**。

| 命令 | 做什么 | 备注 |
|---|---|---|
| `cps host-version-list --host <HOST_ID>` | 查主机各服务包版本（见第 4.2 节） | HCS 8.x 文档可见 |
| `cps package-list` | 查看当前导入的软件包 | 较老 FusionCloud 文档中出现，新版本是否存在以现场为准 |
| `cps service-pkg-list` | 查看服务包/框架版本（老版本文档中曾用于升级排障） | 老版本可见；新版本可能改名 |
| `cps service-package-host-set --host <HOST_ID> --version <PACKAGE_KEY>=<VERSION>` | 给指定主机绑定/设置某服务包版本，例如为节点部署 NVIDIA vGPU 驱动角色的版本选择 | HCS 8.x 部分运维指南可见；包名/版本值必须按文档原样填写 |

```bash
# 只读查看主机服务包版本
cps host-version-list --host <HOST_ID>

# 仅示例（来自 HCS vGPU 驱动适配文档的写法，包名/版本不可照抄）
# cps service-package-host-set --host <HOST_ID> --version nvidia-t4=<VERSION_STRING>
```

> 不建议把老版本中的 `package-list` / `service-pkg-list` 当作 HCS 8.x 的常规巡检命令；如本机没有该子命令，以 `cps --help` 为准。

---

## 8. 高频场景：命令怎么串起来用

### 场景 A：查看某服务部署了哪些组件、实例是否正常

```bash
# 1. 看服务（如 nova）
cps service-list | grep -i nova

# 2. 看 nova 下有哪些组件模板
cps template-list --service nova

# 3. 看 nova-compute 的实例状态与所在主机
cps template-instance-list --service nova nova-compute

# 4. 取异常实例的 runsonhost，查对应主机
cps host-show <HOST_ID>
cps host-role-list <HOST_ID>
```

常见状态：

- `template-instance-list` 的 `status` 常见 `active`、`standby`、`fault`、`unknown` 等；`active` 通常为主用/正常，`standby` 为备用，`fault` 为异常，具体判定看组件 HA 模式和官方说明。
- `host-list` 的 `status` 常见 `normal`、`fault` 等；主机掉电/故障时 `host-show` 也可能是 `fault`。

### 场景 B：查某组件的配置，再按官方指导修改

```bash
# 1. 只读查当前值（先记录原值）
cps template-params-show --service <SERVICE_NAME> <TEMPLATE_NAME> | grep -i <KEY>

# 2. 若参数不存在，看是否属于扩展配置
cps template-ext-params-show --service <SERVICE_NAME> <TEMPLATE_NAME> | grep -i <KEY>

# 3. 确认属于标准配置后更新
cps template-params-update --service <SERVICE_NAME> <TEMPLATE_NAME> \
  --parameter <KEY>=<VALUE>
cps commit

# 4. 复核
cps template-params-show --service <SERVICE_NAME> <TEMPLATE_NAME> | grep -i <KEY>
```

### 场景 C：某主机上某组件需要按维护指南启停

```bash
# 1. 查部署位置和当前状态
cps template-instance-list --service <SERVICE_NAME> <TEMPLATE_NAME>

# 2. 只针对目标 HOST_ID 操作（务必带 --host）
cps host-template-instance-operate --service <SERVICE_NAME> <TEMPLATE_NAME> \
  --action stop --host <HOST_ID>

# 3. 等现场文档要求的时间，观察状态
cps template-instance-list --service <SERVICE_NAME> <TEMPLATE_NAME>

# 4. 按文档启动
cps host-template-instance-operate --service <SERVICE_NAME> <TEMPLATE_NAME> \
  --action start --host <HOST_ID>

# 5. 再次确认恢复 active
cps template-instance-list --service <SERVICE_NAME> <TEMPLATE_NAME>
```

> 不要跳过第 1 步；不要把带 `--host` 的写法省略；不要在未确认副本/业务影响时全量启停。

### 场景 D：主机替换/扩容时查分组、角色、存储和网络

只读定位通常涉及：

```bash
# 主机与角色
cps host-list
cps host-show <OLD_HOST_ID>
cps host-role-list <OLD_HOST_ID>

# 网络组/存储组/资源隔离组/内核组归属
cps hostcfg-list --type network | grep <OLD_HOST_ID>
cps hostcfg-list --type storage | grep <OLD_HOST_ID>
cps hostcfg-list --type resgrp-define
cps hostcfg-list --type kernel

# 主机各网络平面 IP/网关/VLAN
cps host-show <OLD_HOST_ID> | grep -A 5 -E 'storage_data0|tunnel_bearing|external_om'

# 网络平面/集群
cps network-list
cps cluster-list
```

获取旧主机角色/分组信息后，正式替换步骤通常按“旧主机去部署/从 hostcfg 解绑 → 新主机按同规划加入 hostcfg、部署相同角色 → commit → 同步 → 校验”的顺序，**每一步的命令与前提条件必须按对应版本的《故障管理》《运维指南》《维护指南》原文执行**，不要只凭这份速查拼 SOP。

---

## 9. 回显字段怎么读

不同 HCS 小版本列名可能略有差别，常见字段如下：

| 命令 | 常见列 | 怎么理解 |
|---|---|---|
| `cps service-list` | 服务名、描述/功能 | 用来找 service 名 |
| `cps template-list` | 第 1 列 service、第 2 列 template/组件名、后面是说明 | 第 1 列给 `--service`，第 2 列给组件位置参数 |
| `cps template-show` | `pkgname`、`insnum`、`masternum`、`hamode`、`componenttype` 等键值 | 看包名、实例数、主节点数、主备模式、类型 |
| `cps template-instance-list` | `instanceid`、`componenttype`、`status`、`runsonhost`、`omip` | `instanceid` 是实例序号；`runsonhost` 是主机 UUID；`omip` 是实例 OM IP（若有） |
| `cps template-params-show` | 配置键值（Key/Value 或属性/值表） | 重点是 KEY 原名与原值；`grep` 时注意大小写 |
| `cps template-ext-params-show` | `Property` / `Value` | 扩展配置，与普通模板配置分开 |
| `cps host-list` | `id`、`boardtype`、`roles`、`status`、`manageip`、`omip` | `id` 用于后续 `--host`/`host-show`；`roles` 看角色概览；`manageip` 是管理面 IP |
| `cps host-show` | 主机元数据加网络/角色/存储明细 | 查 `storage_data0` 等平面时用 `grep -A` 带上下文 |
| `cps role-list` | role 名、包含模板、描述等 | 找 role 名给 `role-show`/`role-host-list`/`role-host-add` |
| `cps role-host-list` | `role`、`hostid` | 某角色部署在哪些主机 |
| `cps hostcfg-list` | `type`、`name`、`hosts`、`metadata` | 找规则名与主机归属；`hosts` 列可能有多 hostid |
| `cps network-list` | `name`、`segment_id`、`ip`、`ippool`、`subnet`、`gateway`、`vlan`、`host_routes`、`hostcfg`、`description` | `segment_id`/`hostcfg` 常被其他配置引用，先查后改 |

> 判断实例健康时，不要只看 `template-instance-list` 的 `status`；结合 `host-list` 主机状态、组件日志（如 `/var/log/fusionsphere/...`）以及官方巡检/告警处理步骤综合判断。刚执行完启停后状态会短暂变化，等待 1 分钟左右再复核。

---

## 10. 避坑清单（强烈建议先看）

1. **没有 `openstack cps` 这个用法**：直接在控制节点执行 `cps ...`；它不是 `openstack` 的子命令。日常云资源操作用 `nova`/`neutron`/`cinder`/`glance` 等标准客户端，底层组件部署/启停才用 `cps`。
2. **鉴权选错会导致“命令能看懂但跑不了”**：CPS 鉴权只适合底层 CPS 排障，想同时跑 `openstack` 和 `cps` 一般选 OpenStack 管理员环境。`source set_env` 的菜单序号各版本可能不同，按提示选。
3. **写操作后别忘 `cps commit`**：多数 `update/add/del` 不提交不生效；提交后别立刻断言成功，要 `show` 回查并等待同步/必要时重启。
4. **`--host` 漏写等于扩大作用范围**：`host-template-instance-operate` 不带 `--host` 通常在部署了该组件的所有主机上执行，可能全量停服。永远先查实例，再显式带目标 `HOST_ID`。
5. **UUID 不要手敲/猜测**：`--host`、`--hostid`、`runsonhost` 都是带连字符的 UUID；从回显复制，注意 `runsonhost` 拼写、不要拿 `manageip`/主机名/实例序号当 hostid。
6. **`role-add` ≠ `role-host-add`**：前者新增角色定义，后者把角色部署到主机；`role-host-delete` 是去部署，不是删除角色定义。角色变更要等同步完成。
7. **`host-delete` 不是故障主机替换命令**：官方故障处理中该命令用于“误接入主机”的清理，且前面通常要清理 hostcfg 和角色。正常故障主机替换请走标准替换流程。
8. **hostcfg 高风险**：`hostcfg-host-delete`、`hostcfg-item-update`、`hostcfg-add` 等会影响主机网络/磁盘/内核，必须按对应版本的完整步骤做；涉及存储规则时，删/改后可能还要 UI 清理、同步、`df -h` 检查，不能只看 `commit` 成功。
9. **标准配置与扩展配置分清**：`template-params-show` 查不到，不一定不存在；用 `template-ext-params-show` 再确认。扩展项新增用 `...ext-params-add`，更新用 `...ext-params-update`，删除用 `...ext-params-del`（没有 `=VALUE`）。
10. **带集群的网元组件要带 `--cluster`**：查询 vrouter、nat-gateway、vpc-endpoint、elb 等网元虚拟机配置时，通常需先用 `cps cluster-list` 找到 cluster 再查；不带可能查不到默认集群或不是你要的实例。
11. **不要用 `swap` 当普通重启**：`swap` 是主备倒换，仅特定主备组件支持；普通启停只有 `start`/`stop`，通常需两步并等待状态。
12. **命令/参数跨版本有差异**：`template-params-*` 等子命令在文档中可能因版本/OCR 出现连字符/下划线差异；先 `cps --help`/`cps <命令> --help`。本文列出的低频命令（`service-update`、`template-update`、`role-add`、`role-update`、`package-list`、`service-pkg-list` 等）不建议凭记忆在生产手工使用。
13. **别把示例当生产脚本**：`<...>` 占位符、`--copy-from`、`--hostcfg` 组合值、分区/卷组/网卡名都必须以现场实际查询结果为准；变更前保留只读回显作为回退依据。
14. **口令与敏感配置不要外传**：`source set_env`、`template-params-show` 可能涉及口令/密钥/加密值，截图和日志注意脱敏。

---

## 11. 参考来源

以下为本文主要依据的公开资料。华为文档链接可能随版本更新，若打不开可在华为企业技术支持网站按文档编号/标题搜索；社区文章仅作命令名与解释的交叉参考。

### 华为官方文档

1. [Huawei Cloud Stack 8.2.1 O&M Guide 08 — Command Execution Methods](https://support.huawei.com/enterprise/en/doc/EDOC1100296026/858d796d/command-execution-methods)（安全/非安全执行方式、nova/cinder/cps 命令）
2. [裸金属服务器（BMS）8.6.0 使用指南 — 导入环境变量](https://support.huawei.cn/enterprise/zh/doc/EDOC1100520316/7e031485)（`source set_env`、CPS 鉴权与仅限 CPS 命令的说明）
3. [Huawei Cloud Stack 8.2.1 O&M Guide 08 — Appendix](https://support.huawei.com/enterprise/en/doc/EDOC1100296026/cc01406e/appendix)（`cps template-instance-list --service cps ...` 巡检 CPS 自身组件）
4. [Huawei Cloud Stack 8.6.0 O&M Guide 03 — Changing the External_OM IP Address of the FusionStorage Storage Pool](https://support.huawei.com/enterprise/en/doc/EDOC1100522630/c26740f1/changing-the-external_om-ip-address-of-the-fusionstorage-storage-pool)（`host-show`、`network-list`、`hostcfg-list`、`network-update` 实例）
5. [Huawei Cloud Stack 8.3.1 O&M Guide 08 — Management Node](https://support.huawei.com/enterprise/en/doc/EDOC1100372107/ff1fb0e1/management-node)（`role-host-delete`、`role-host-add`、`cps commit`、`hostcfg-host-add` 等）
6. [Huawei Cloud Stack 8.5.1 O&M Guide 06 — Canceling the Interconnection with or Reconnecting to the Arbitration Service](https://support.huawei.com/enterprise/en/doc/EDOC1100453464/55b59979/canceling-the-interconnection-with-or-reconnecting-to-the-arbitration-service)（`hostcfg-item-update --type site ... --item arbitration`）
7. [Huawei Cloud Stack 8.5.1 O&M Guide 06 — Abnormal VM Status After a Cross-AZ HA Network Fault Is Rectified](https://support.huawei.com/enterprise/en/doc/EDOC1100453464/2f1cf205/abnormal-vm-status-after-a-cross-az-ha-network-fault-is-rectified)（`host-template-instance-operate --action stop/start`、`template-ext-params-del`、`cps commit`）
8. [华为云Stack 8.5.1 运维指南 07（含 `host-list`、组件实例查询等维护示例）](https://support.huawei.com/enterprise/zh/doc/EDOC1100453463/a9840e8b)（`host-list`、`template-instance-list`、`template-params-show --cluster`）
9. [Huawei Cloud Stack 8.5.0 ENS Maintenance Guide — Checking the Status of the Components on the Local Nodes of ENS](https://support.huawei.com/enterprise/en/doc/EDOC1100402943/4ec8485b/checking-the-status-of-the-components-on-the-local-nodes-of-ens)（`pod-list`、`cps-pod-role-get`、POD 场景）
10. [华为云Stack 8.2.1 运维指南 06 — 如何手动同步主机配置](https://support.huawei.com/enterprise/zh/doc/EDOC1100296027/b5607067)（`hostid-mac-list`）
11. [FusionSphere OpenStack 告警参考（含 `hostcfg-item-add`、`template-ext-params-update` 等大量实际命令片段）](https://support.huawei.com/enterprise/zh/doc/EDOC1100239383/ab883b0)（实际运维命令示例）
12. [HCS 运维指南 06 — 修改资源池参数（模板参数更新示例）](https://support.huawei.com/enterprise/en/doc/EDOC1100522630/9d3623f1/resource-pools)（`template-params-update ... --parameter update_interval=...` + `cps commit`）
13. [HCS RPG 操作指南 PDF（vGPU 驱动角色服务包版本设置示例）](https://doc.hcs.huawei.com/zh-cn/rpg/doc/download/pdf/rpg-operation.pdf)（`service-package-host-set`）

### 社区/技术博客交叉参考（非官方，仅用于补全命令清单与释义）

14. [CSDN — HCS命令合集（含 CPS 命令 1～19 的中文说明）](https://blog.csdn.net/qq_39581505/article/details/129795487)
15. [CSDN — 华为云Stack故障处理：OpenStack故障排查常用命令（CPS命令表）](https://blog.csdn.net/cuichongxin/article/details/135125798)
16. [华为O3社区 — HCS主机掉电重启后获取不到IP（hostid-mac 相关命令）](https://cn.o3community.huawei.cn/cn/zh/forum/1358950823329681409?blogId=bb27c27f-cd7e-4fde-8706-66f8fb63d063)
17. [华为O3社区 — HCS831 EGW网元和CVS网元的配置项如何查看（`template-params-show --cluster` 示例）](https://cn.o3community.huawei.cn/cn/zh/forum/1358950823329681409?blogId=79073d7a-1e9f-4824-84fb-0d1008c8387a)
18. [华为论坛 — Hcs里，常用的nova命令有哪些（CPS 查看/启停 nova 组件实例的用法）](https://forum.huawei.com/enterprise/cn/zh/thread/blog/2ae0784a-ab21-4bae-99ba-59458d48628c)

---

### 附：本文命令索引（按字母序速查）

| 子命令/命令 | 一句话作用 | 主要章节 |
|---|---|---|
| `cps cluster-list` | 查管理集群 | 6.2 |
| `cps commit` | 提交暂存配置 | 6.3 |
| `cps host-delete` | 删除误接入主机（极高风险） | 4.2 |
| `cps host-list` | 查所有主机 | 4.2 |
| `cps host-role-list` | 查主机上的角色 | 4.1 |
| `cps host-show` | 查主机详情 | 4.2 |
| `cps host-template-instance-list` | 查某主机上的组件实例 | 4.2 |
| `cps host-template-instance-operate` | 启停/倒换/实时查询组件实例 | 4.4 |
| `cps host-version-list` | 查主机服务包版本 | 4.2 / 7 |
| `cps hostcfg-add` | 新增 hostcfg 规则 | 5.2 |
| `cps hostcfg-host-add` | 主机加入配置组 | 5.2 |
| `cps hostcfg-host-delete` | 主机移出配置组 | 5.2 |
| `cps hostcfg-item-add` | 规则内新增 item | 5.3 |
| `cps hostcfg-item-delete` | 规则内删除 item | 5.3 |
| `cps hostcfg-item-update` | 规则内更新 item | 5.3 |
| `cps hostcfg-list` | 列出配置规则 | 5.1 |
| `cps hostcfg-show` | 查看规则详情 | 5.1 |
| `cps hostid-mac-add` | 新增 hostid-MAC 映射 | 4.3 |
| `cps hostid-mac-list` | 查 hostid-MAC 映射 | 4.3 |
| `cps hostid-mac-update` | 更新 hostid-MAC 映射 | 4.3 |
| `cps network-list` | 查网络平面 | 6.1 |
| `cps network-update` | 更新网络平面属性 | 6.1 |
| `cps package-list` | 查已导入软件包（老版本/低频） | 7 |
| `cps pod-list` | 查 POD zone | 6.2 |
| `cps role-add` | 新增角色定义 | 4.1 |
| `cps role-host-add` | 角色部署到主机 | 4.1 |
| `cps role-host-delete` | 角色从主机移除 | 4.1 |
| `cps role-host-list` | 角色部署在哪些主机 | 4.1 |
| `cps role-list` | 查所有角色 | 4.1 |
| `cps role-show` | 查角色详情 | 4.1 |
| `cps role-update` | 更新角色定义 | 4.1 |
| `cps service-list` | 查所有服务 | 3.1 |
| `cps service-package-host-set` | 设置主机服务包版本 | 7 |
| `cps service-pkg-list` | 查服务包版本（老版本） | 7 |
| `cps service-show` | 查服务详情 | 3.1 |
| `cps service-update` | 更新服务信息（低频） | 3.1 |
| `cps template-ext-params-add` | 新增扩展配置项 | 3.3 |
| `cps template-ext-params-del` | 删除扩展配置项 | 3.3 |
| `cps template-ext-params-show` | 查扩展配置项 | 3.3 |
| `cps template-ext-params-update` | 更新扩展配置项 | 3.3 |
| `cps template-instance-list` | 查组件实例列表/状态 | 3.1 |
| `cps template-instance-show` | 查单个组件实例详情 | 3.1 |
| `cps template-list` | 查组件模板列表 | 3.1 |
| `cps template-params-list` | 列配置项 | 3.1 |
| `cps template-params-show` | 查标准配置项 | 3.1 |
| `cps template-params-update` | 更新标准配置项 | 3.2 |
| `cps template-show` | 查组件模板详情 | 3.1 |
| `cps template-update` | 更新组件模板信息（低频） | 3.1 |
| `cps-pod-role-get`（helper） | 解析 POD 内 role/component 名称 | 6.2 |
