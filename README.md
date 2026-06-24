# TokenCalculator

计算并显示每次 LLM 对话消耗的 Token 数量的 AstrBot 插件。

## 功能

- 在每次 LLM 响应后自动获取 `completion_tokens`、`prompt_tokens`、`total_tokens`，追加到回复消息末尾
- 支持通过命令实时切换统计开关
- 支持自定义输出格式模板
- 提供精细的权限控制（管理员白名单）

## 命令

| 命令 | 功能 |
|------|------|
| `/CacuToken` | 切换 Token 统计的开启/关闭（大小写敏感，严格匹配） |
| `/tc` 或 `tc` | 同上，可通过配置 `custom_commands` 自定义触发词 |

## 配置项

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `enabled` | bool | `true` | 插件总开关，关闭后不收集也不追加 Token 用量 |
| `append_to_reply` | bool | `true` | 是否将 Token 用量追加到 LLM 回复末尾 |
| `command_toggle_enabled` | bool | `true` | 是否允许通过命令切换运行时开关 |
| `custom_commands` | list | `["tc"]` | 自定义切换指令列表，每行一个（无需写 `/`） |
| `manager_whitelist_enabled` | bool | `false` | 是否启用管理员白名单 |
| `manager_whitelist` | list | `[]` | 允许管理本插件的用户 ID 列表，AstrBot 全局管理员始终允许 |
| `unauthorized_reply_enabled` | bool | `false` | 无权限时是否回复提示消息 |
| `output_template` | text | `"\n\n(completion_tokens:{completion_tokens}, prompt_tokens:{prompt_tokens}, total_tokens:{total_tokens})"` | 输出格式模板，支持 `{completion_tokens}`、`{prompt_tokens}`、`{total_tokens}` 三个变量 |

## 权限说明

权限判定优先级（从高到低）：

1. **AstrBot 全局管理员** — 始终允许管理
2. **管理员白名单** — 当 `manager_whitelist_enabled: true` 时生效，仅白名单内的用户 ID 可以管理
3. **全部允许** — 当 `manager_whitelist_enabled: false`（默认）时，所有用户均可使用切换命令

## 注意事项

- 仅返回 Token 用量信息的 provider 可用（如 OpenAI API 等）
- `enabled` 配置为 `false` 时，命令无法强制开启统计
- 同一用户 2 秒内重复发送相同切换指令会被去重
