import Link from 'next/link';
import { ArrowLeft, Braces, ListChecks } from 'lucide-react';

import { PageHeader } from '@/components/page-header';

const assertionTypes = [
  {
    type: 'status_code',
    purpose: '校验 HTTP 状态码',
    fields: 'expected（默认 200）',
    example: 'expected = 200',
  },
  {
    type: 'jsonpath',
    purpose: '从 JSON 响应体取值后比较',
    fields: 'expr + op + expected',
    example: 'expr = $.data.token，op = ne，expected = 空字符串',
  },
  {
    type: 'header',
    purpose: '校验响应头',
    fields: 'expr（响应头名）+ op + expected',
    example: 'expr = Content-Type，op = contains，expected = application/json',
  },
  {
    type: 'response_time',
    purpose: '校验接口耗时（毫秒）',
    fields: 'op + expected（默认 3000）',
    example: 'op = lte，expected = 800',
  },
  {
    type: 'contains',
    purpose: '响应全文包含指定文本',
    fields: 'op + expected',
    example: 'expected = "success":true',
  },
  {
    type: 'json_schema',
    purpose: '校验响应结构（类型/必填/枚举）',
    fields: 'schema（或 expected 填 JSON Schema）',
    example: '{"type":"object","required":["code","data"]}',
  },
  {
    type: 'regex',
    purpose: '正则匹配响应全文',
    fields: 'expr（或 pattern）填正则表达式',
    example: '"token"\\s*:\\s*"\\w+"',
  },
  {
    type: 'xpath',
    purpose: '从 XML 响应取节点文本',
    fields: 'expr 填 XPath',
    example: './root/user/name',
  },
];

const operators = [
  ['eq', '等于', '任意类型，按值比较'],
  ['ne', '不等于', '任意类型'],
  ['contains', '包含', '实际值包含期望值（字符串/数组）'],
  ['in', '属于', '期望值为数组，实际值在其中'],
  ['not_in', '不属于', '期望值为数组，实际值不在其中'],
  ['gt / gte', '大于 / 大于等于', '实际值与期望值需为数字'],
  ['lt / lte', '小于 / 小于等于', '实际值与期望值需为数字；响应时间推荐 lte'],
];

const commonIssues = [
  {
    problem: '断言报「变量未定义: xxx」',
    reason: '变量名拼写不一致，或该变量来自后续步骤；数据驱动行请用 row.字段名 引用',
  },
  {
    problem: '断言报「JSONPath 表达式非法」',
    reason: '执行引擎使用 jsonpath-ng 语法，数组下标写作 $.data.items[0].id，全量写作 $.data.items[*].id',
  },
  {
    problem: '期望 contains \'\'，实际 None',
    reason: '该条断言没有开启「期望值为空时跳过」，反向数据行未提供文案时请勾选 skip_if_empty',
  },
  {
    problem: '想断言 4xx 却一直失败',
    reason: '步骤默认会校验状态码 200，需要把「期望状态码」改成 400 等实际值，或删除该条状态码断言',
  },
  {
    problem: 'response_time 断言总失败',
    reason: '比较符要用 lte（小于等于），用 eq 会要求耗时精确等于某个毫秒数',
  },
];

const extractSources = [
  ['body', '响应体', 'JSONPath，如 $.data.token、$.data.items[0].id'],
  ['header', '响应头', '响应头名，如 Authorization、Set-Cookie'],
  ['status_code', '状态码', '无需表达式，直接取本次请求的 HTTP 状态码'],
];

function Code({ children }: { children: React.ReactNode }) {
  return (
    <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px] text-slate-700">
      {children}
    </code>
  );
}

function Block({ children }: { children: string }) {
  return (
    <pre className="mt-2 overflow-x-auto rounded-md border border-slate-200 bg-slate-900 p-3 font-mono text-[11px] leading-5 text-slate-100">
      {children}
    </pre>
  );
}

function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-slate-200">
      <table className="w-full text-left text-xs">
        <thead className="bg-slate-50 text-slate-500">
          <tr>
            {head.map((item) => (
              <th key={item} className="whitespace-nowrap px-3 py-2 font-medium">
                {item}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex} className="align-top">
              {row.map((cell, cellIndex) => (
                <td key={cellIndex} className="px-3 py-2 text-slate-600">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function HelpPage() {
  return (
    <div className="mx-auto max-w-4xl pb-10">
      <PageHeader
        title="断言与变量提取使用说明"
        description="用例编排中断言与变量提取的完整用法，含类型、比较符、占位符与常见问题"
        actions={
          <Link
            href="/testcases"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 hover:border-blue-300 hover:text-blue-600"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            返回用例编排
          </Link>
        }
      />

      <nav className="mb-5 flex flex-wrap gap-2 text-xs">
        <a
          href="#assertion"
          className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-blue-700 hover:bg-blue-100"
        >
          <ListChecks className="h-3.5 w-3.5" />
          断言使用说明
        </a>
        <a
          href="#extract"
          className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-emerald-700 hover:bg-emerald-100"
        >
          <Braces className="h-3.5 w-3.5" />
          变量提取使用说明
        </a>
      </nav>

      <section id="assertion" className="scroll-mt-20 rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">一、断言（Assertion）</h2>
        <p className="mt-2 text-xs leading-6 text-slate-600">
          每个步骤的请求发出后，执行引擎会按配置顺序逐条校验断言，任意一条不通过即判定该步骤失败。
          断言中的期望值支持变量占位符，因此同一组断言可以被多行数据驱动复用。
        </p>

        <h3 className="mt-5 text-xs font-semibold text-slate-800">1. 断言类型</h3>
        <Table
          head={['类型', '用途', '关键字段', '示例']}
          rows={assertionTypes.map((item) => [
            <span className="font-mono text-[11px] text-blue-700">{item.type}</span>,
            item.purpose,
            <span className="font-mono text-[11px]">{item.fields}</span>,
            <span className="font-mono text-[11px] text-slate-500">{item.example}</span>,
          ])}
        />

        <h3 className="mt-5 text-xs font-semibold text-slate-800">2. 比较符 op</h3>
        <Table
          head={['op', '含义', '说明']}
          rows={operators.map((item) => [
            <span className="font-mono text-[11px] text-blue-700">{item[0]}</span>,
            item[1],
            item[2],
          ])}
        />

        <h3 className="mt-5 text-xs font-semibold text-slate-800">3. 期望值与占位符</h3>
        <p className="mt-2 text-xs leading-6 text-slate-600">
          期望值、表达式都可以写占位符：<Code>{'{{变量名}}'}</Code> 引用环境变量 / 用例变量 / 前序步骤提取结果；
          <Code>{'{{row.字段名}}'}</Code> 引用当前数据驱动行；内置动态变量 <Code>{'{{$timestamp}}'}</Code>、
          <Code>{'{{$uuid}}'}</Code>、<Code>{'{{$randomInt}}'}</Code>、<Code>{'{{$randomString}}'}</Code>。
        </p>

        <h3 className="mt-5 text-xs font-semibold text-slate-800">4. 期望值为空时跳过（skip_if_empty）</h3>
        <p className="mt-2 text-xs leading-6 text-slate-600">
          正向与反向数据行共用同一组断言时，开启「期望值为空时跳过」：当占位符在当前行没有值、或变量未定义时，
          该条断言直接视为通过，不再校验。只对期望值生效，表达式仍会正常渲染。
        </p>
        <Block>{`// 错误文案断言：正向行 expect_message 为空 → 跳过；反向行有值 → 校验
{
  "type": "jsonpath",
  "expr": "$.message",
  "op": "contains",
  "expected": "{{expect_message}}",
  "skip_if_empty": true
}`}</Block>

        <h3 className="mt-5 text-xs font-semibold text-slate-800">5. 常用断言示例</h3>
        <Block>{`# 登录成功：状态码 + 业务码 + 字段存在
{"type": "status_code", "expected": 200}
{"type": "jsonpath", "expr": "$.code", "op": "eq", "expected": 0}
{"type": "jsonpath", "expr": "$.data.token", "op": "ne", "expected": ""}

# 分页接口：结构 + 数值比较
{"type": "json_schema", "schema": {"type": "object", "required": ["total", "items"]}}
{"type": "jsonpath", "expr": "$.total", "op": "gte", "expected": 1}

# 性能与响应头
{"type": "response_time", "op": "lte", "expected": 800}
{"type": "header", "expr": "Content-Type", "op": "contains", "expected": "application/json"}

# 文本/XML 响应
{"type": "contains", "expected": "success"}
{"type": "xpath", "expr": "./root/status", "op": "eq", "expected": "ok"}`}</Block>

        <h3 className="mt-5 text-xs font-semibold text-slate-800">6. 常见问题</h3>
        <Table
          head={['现象', '原因与处理']}
          rows={commonIssues.map((item) => [item.problem, item.reason])}
        />
      </section>

      <section
        id="extract"
        className="mt-5 scroll-mt-20 rounded-lg border border-slate-200 bg-white p-5"
      >
        <h2 className="text-sm font-semibold text-slate-900">二、变量提取（Extract）</h2>
        <p className="mt-2 text-xs leading-6 text-slate-600">
          步骤请求成功后，按提取规则把响应中的值写入执行上下文；后续步骤可以在请求头、查询参数、请求体、
          断言期望值与步骤条件（when）中用 <Code>{'{{变量名}}'}</Code> 引用。
        </p>

        <h3 className="mt-5 text-xs font-semibold text-slate-800">1. 提取来源</h3>
        <Table
          head={['来源', '含义', '表达式写法']}
          rows={extractSources.map((item) => [
            <span className="font-mono text-[11px] text-emerald-700">{item[0]}</span>,
            item[1],
            <span className="font-mono text-[11px] text-slate-500">{item[2]}</span>,
          ])}
        />
        <p className="mt-2 text-[11px] leading-5 text-slate-500">
          响应体不是合法 JSON、或表达式没有匹配到任何值时，会报「变量提取失败: 变量名」，该步骤判定失败。
          需要容忍空值时，请改用断言的可跳过能力，而不是提取。
        </p>

        <h3 className="mt-5 text-xs font-semibold text-slate-800">2. 完整串联示例</h3>
        <p className="mt-2 text-xs leading-6 text-slate-600">
          第一步登录并提取 token，第二步用 token 请求用户信息并提取用户名，第三步在条件满足时校验。
        </p>
        <Block>{`# 步骤 1：登录
POST /api/v1/auth/login
body: {"username": "{{username}}", "password": "{{password}}"}
extract:
  - name: token,      source: body,   expr: $.data.token
  - name: user_id,    source: body,   expr: $.data.user.id
  - name: status,     source: status_code
  - name: trace_id,   source: header, expr: X-Trace-Id

# 步骤 2：携带 token 请求用户信息
GET /api/v1/profile
headers: {"Authorization": "Bearer {{token}}"}
assertions:
  - {"type": "jsonpath", "expr": "$.data.id", "op": "eq", "expected": "{{user_id}}"}

# 步骤 3：仅当 token 存在时执行
when: "{{token}} != ''"
GET /api/v1/orders?userId={{user_id}}`}</Block>

        <h3 className="mt-5 text-xs font-semibold text-slate-800">3. 注意事项</h3>
        <ul className="mt-2 space-y-1.5 text-xs leading-6 text-slate-600">
          <li>· 变量名大小写敏感，建议使用小写字母加下划线，如 token、user_id。</li>
          <li>· 提取发生在请求成功之后、断言之前，因此同一步骤的断言可以直接引用本步骤提取的变量。</li>
          <li>· 提取结果只在当前这次执行内有效，不会写回用例或环境变量。</li>
          <li>· 变量名与环境变量、用例变量重名时，后写入的步骤提取值优先生效。</li>
          <li>· 状态码来源无需填写表达式，其余来源的表达式留空会报提取失败。</li>
        </ul>
      </section>
    </div>
  );
}
