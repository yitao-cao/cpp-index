# C/C++ Function Indexer

一个用于对 C/C++ 代码工程建立函数索引库的 Python 工具。支持解析函数定义、提取调用关系、快速查询等功能。

## 功能特性

- **索引构建**：扫描指定 C/C++ 工程目录，解析所有源文件（.c, .cpp, .h, .hpp, .cc, .cxx）
- **函数解析**：提取函数名称、所在文件、行号范围、完整代码
- **调用关系**：自动分析函数调用者（callers）和被调用者（callees）
- **增量索引**：支持增量更新，只重新解析修改过的文件
- **快速查询**：通过 SQLite 数据库实现毫秒级查询
- **命令行界面**：提供友好的 CLI 工具

## 安装

### 从源码安装

```bash
# 克隆仓库
git clone <repository-url>
cd cpp-indexer

# 安装依赖
pip install -r requirements.txt

# 安装包
pip install -e .
```

### 依赖项

- Python 3.10+
- click >= 8.0.0
- tree-sitter >= 0.21.0
- tree-sitter-c >= 0.21.0
- tree-sitter-cpp >= 0.21.0
- rich >= 13.0.0

## 使用方法

### 构建索引

```bash
# 为项目构建索引
cpp-indexer build /path/to/cpp/project --output index.db

# 完全重建索引
cpp-indexer build /path/to/cpp/project --output index.db --full

# 详细输出
cpp-indexer build /path/to/cpp/project --output index.db --verbose
```

### 查询函数

```bash
# 查询指定函数
cpp-indexer query main --index index.db

# 显示所有重载/定义
cpp-indexer query calculate_sum --index index.db --all

# 显示完整函数代码
cpp-indexer query main --index index.db --code
```

输出示例：
```
Function: main
File: src/main.cpp
Lines: 15-45
Type: Definition
Return type: int
Parameters: (int argc, char** argv)
Calls: ['parse_args', 'init_system', 'run_loop', 'cleanup']
Called by: []

Code:
   1  int main(int argc, char** argv) {
   2      // ... 完整代码
   3  }
```

### 列出函数

```bash
# 列出所有函数
cpp-indexer list --index index.db

# 按模式过滤
cpp-indexer list --index index.db --pattern "calculate"

# 输出为 JSON 格式
cpp-indexer list --index index.db --json
```

### 搜索函数

```bash
# 按名称模式搜索
cpp-indexer search "get_" --index index.db
```

### 查看调用图

```bash
# 显示函数调用关系
cpp-indexer graph main --index index.db

# 指定深度
cpp-indexer graph main --index index.db --depth 3

# 输出为 JSON 格式
cpp-indexer graph main --index index.db --json
```

输出示例：
```
main (src/main.cpp:15-45)
    Calls:
      └── parse_args (src/args.cpp:10-20)
          └── validate_arg (src/utils.cpp:5-10)
      └── init_system (src/init.cpp:30-50)

Called by:
  • None (entry point)
```

### 查看统计信息

```bash
cpp-indexer stats --index index.db
```

输出示例：
```
Index Statistics
  Total functions: 156
  Definitions: 142
  Declarations: 14
  Total files: 12

Files by extension:
  .cpp: 8
  .h: 4
```

## 项目结构

```
cpp-indexer/
├── src/
│   └── cpp_indexer/
│       ├── __init__.py
│       ├── models.py      # 数据模型
│       ├── parser.py      # Tree-sitter 解析器
│       ├── database.py    # SQLite 数据库
│       ├── indexer.py     # 主索引器
│       └── cli.py         # 命令行接口
├── tests/
│   ├── __init__.py
│   ├── test_parser.py
│   ├── test_database.py
│   ├── test_indexer.py
│   └── sample_project/    # 测试用示例项目
├── pyproject.toml
├── requirements.txt
└── README.md
```

## Python API

也可以作为 Python 库使用：

```python
from cpp_indexer import Indexer

# 创建索引器
indexer = Indexer("index.db")

# 构建索引
stats = indexer.build_index("/path/to/project")

# 查询函数
func = indexer.query("main")
if func:
    print(f"Function: {func.name}")
    print(f"File: {func.file_path}")
    print(f"Lines: {func.start_line}-{func.end_line}")
    print(f"Calls: {func.callees}")
    print(f"Called by: {func.callers}")

# 搜索函数
results = indexer.search("get_")

# 获取调用图
graph = indexer.get_call_graph("main", depth=2)

# 关闭连接
indexer.close()
```

## 数据模型

### FunctionInfo

```python
@dataclass
class FunctionInfo:
    name: str                    # 函数名称
    file_path: str               # 所在文件路径
    start_line: int              # 起始行号
    end_line: int                # 终止行号
    code: str                    # 完整函数代码
    return_type: str             # 返回类型
    parameters: str              # 参数列表
    is_definition: bool          # 是定义还是声明
    callers: list[str]           # 调用该函数的函数列表
    callees: list[str]           # 该函数调用的函数列表
```

## 限制

- 模板函数的解析可能不完整
- 宏定义的函数可能无法正确识别
- 函数指针调用可能无法追踪
- 内联函数在头文件中的定义会被解析

## 开发

### 运行测试

```bash
# 安装开发依赖
pip install -e ".[dev]"

# 运行测试
pytest

# 带覆盖率报告
pytest --cov=cpp_indexer
```

### 代码风格

项目遵循 PEP 8 代码风格规范。

## License

MIT License
