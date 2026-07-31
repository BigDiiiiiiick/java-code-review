"""
代码质量问题追踪器

维护扫描历史数据库，追踪每个问题的生命周期：
发现 → 持续存在 → 修复 → 验证消失 / 标记误报

用法:
    jcr track init                          # 初始化追踪数据库
    jcr track scan --dir src/main/java/     # 扫描并追踪变化
    jcr track trends                        # 查看趋势
    jcr track mark <id> --status fixed      # 标记为已修复
    jcr track stats                         # 统计摘要
"""

import os
import sys
import json
import hashlib
import subprocess
from pathlib import Path
from datetime import datetime
from collections import defaultdict


def get_db_path():
    """获取追踪数据库路径"""
    # 默认在当前目录下
    return os.path.join(os.getcwd(), '.jcr-tracker-db.json')


def issue_fingerprint(issue):
    """生成问题唯一指纹"""
    raw = f"{issue['file']}:{issue['line']}:{issue['dimension']}:{issue['title']}"
    return hashlib.md5(raw.encode('utf-8')).hexdigest()[:16]


def load_db(db_path=None):
    """加载追踪数据库"""
    if db_path is None:
        db_path = get_db_path()

    if os.path.exists(db_path):
        try:
            with open(db_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass

    return {'version': 1, 'issues': {}, 'scans': []}


def save_db(db, db_path=None):
    """保存追踪数据库"""
    if db_path is None:
        db_path = get_db_path()

    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    with open(db_path, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


def cmd_init(db_path=None):
    """初始化追踪数据库"""
    if db_path is None:
        db_path = get_db_path()

    if os.path.exists(db_path):
        print(f'⚠️  追踪数据库已存在: {db_path}')
        print('   如需重建，请删除后重试')
        return db_path

    db = {'version': 1, 'issues': {}, 'scans': []}
    save_db(db, db_path)
    print(f'✅ 追踪数据库已创建: {db_path}')
    return db_path


def cmd_scan(issues, db_path=None):
    """运行扫描并更新追踪

    Args:
        issues: 当前扫描发现的问题列表
        db_path: 数据库路径
    """
    if db_path is None:
        db_path = get_db_path()

    db = load_db(db_path)
    today = datetime.now().strftime('%Y-%m-%d')

    # 记录本次扫描
    scan_record = {
        'date': today,
        'total_issues': len(issues),
        'critical': sum(1 for i in issues if i['severity'] == 'critical'),
        'major': sum(1 for i in issues if i['severity'] == 'major'),
        'minor': sum(1 for i in issues if i['severity'] == 'minor'),
        'suggestion': sum(1 for i in issues if i['severity'] == 'suggestion'),
    }
    db['scans'].append(scan_record)

    # 更新问题状态
    current_ids = set()
    new_count = 0
    fixed_count = 0

    for iss in issues:
        iid = issue_fingerprint(iss)
        current_ids.add(iid)

        if iid not in db['issues']:
            db['issues'][iid] = {
                'file': iss['file'],
                'line': iss['line'],
                'dimension': iss['dimension'],
                'severity': iss['severity'],
                'title': iss['title'],
                'first_seen': today,
                'last_seen': today,
                'seen_count': 1,
                'status': 'open',
                'history': [{'date': today, 'action': 'found'}],
            }
            new_count += 1
        else:
            entry = db['issues'][iid]
            entry['last_seen'] = today
            entry['seen_count'] += 1
            entry['severity'] = iss['severity']
            entry['history'].append({'date': today, 'action': 'still_present'})

            if entry['status'] == 'fixed':
                entry['status'] = 'reopened'
                entry['history'].append({'date': today, 'action': 'reopened'})

    # 检测已修复的问题
    for iid, entry in db['issues'].items():
        if iid not in current_ids and entry['status'] == 'open':
            entry['status'] = 'fixed'
            entry['history'].append({'date': today, 'action': 'auto_fixed'})
            fixed_count += 1

    save_db(db, db_path)

    print(f'\n📊 扫描结果:')
    print(f'   总问题: {len(issues)}')
    print(f'   🔴 {scan_record["critical"]}  🟠 {scan_record["major"]}  '
          f'🟡 {scan_record["minor"]}  🔵 {scan_record["suggestion"]}')
    if new_count:
        print(f'   🆕 新增: {new_count}')
    if fixed_count:
        print(f'   ✅ 自动标记已修复: {fixed_count}')
    print(f'\n   历史扫描次数: {len(db["scans"])}')

    return scan_record


def cmd_trends(db_path=None):
    """查看趋势"""
    if db_path is None:
        db_path = get_db_path()

    db = load_db(db_path)
    if not db['scans']:
        print('暂无扫描记录。运行 jcr track scan 开始追踪')
        return

    print('\n' + '=' * 60)
    print('  📊 代码质量趋势')
    print('=' * 60)

    scans = db['scans']
    if len(scans) >= 2:
        first = scans[0]
        last = scans[-1]
        print(f'  时间范围: {first["date"]} → {last["date"]}')
        print(f'  扫描次数: {len(scans)}')
        print()

        def trend_str(old, new):
            if new < old:
                pct = (old - new) / max(old, 1) * 100
                return f'{old} → {new} ↓ {pct:.0f}%  ✅'
            elif new > old:
                pct = (new - old) / max(old, 1) * 100
                return f'{old} → {new} ↑ {pct:.0f}%  ⚠️'
            return f'{old} → {new}  →'

        print(f'  🔴 Critical:  {trend_str(first["critical"], last["critical"])}')
        print(f'  🟠 Major:     {trend_str(first["major"], last["major"])}')
        print(f'  🟡 Minor:     {trend_str(first["minor"], last["minor"])}')
        print(f'  🔵 Suggest:   {trend_str(first["suggestion"], last["suggestion"])}')
        print(f'  📦 总计:      {trend_str(first["total_issues"], last["total_issues"])}')

    # 当前状态
    issues = db['issues']
    open_issues = [i for i in issues.values() if i['status'] == 'open']
    fp_issues = [i for i in issues.values() if i['status'] == 'false_positive']

    print(f'\n  当前开放: {len(open_issues)}')
    print(f'  标记误报: {len(fp_issues)}')
    print(f'  历史总计: {len(issues)}')

    # Top 文件
    file_counts = defaultdict(int)
    for i in open_issues:
        file_counts[i['file']] += 1

    if file_counts:
        print(f'\n  🔍 最需要关注的 5 个文件:')
        for f, c in sorted(file_counts.items(), key=lambda x: -x[1])[:5]:
            print(f'    {c:3d}  {f}')

    print('=' * 60)


def cmd_mark(issue_id, status, reason=None, db_path=None):
    """标记问题状态"""
    if db_path is None:
        db_path = get_db_path()

    db = load_db(db_path)

    if issue_id not in db['issues']:
        print(f'❌ 未找到 ID: {issue_id}')
        return

    entry = db['issues'][issue_id]
    old_status = entry['status']
    entry['status'] = status
    entry['history'].append({
        'date': datetime.now().strftime('%Y-%m-%d'),
        'action': f'marked_{status}',
        'reason': reason or '',
    })

    if reason:
        entry['false_positive_reason'] = reason

    save_db(db, db_path)
    print(f'✅ {entry["title"]} — {old_status} → {status}')
    if reason:
        print(f'   原因: {reason}')


def cmd_stats(db_path=None):
    """统计摘要"""
    if db_path is None:
        db_path = get_db_path()

    db = load_db(db_path)
    issues = db['issues']

    status_counts = defaultdict(int)
    sev_counts = defaultdict(int)
    for i in issues.values():
        status_counts[i['status']] += 1
        sev_counts[i['severity']] += 1

    print(f'\n问题追踪统计:')
    print(f'  总记录: {len(issues)}')
    print(f'  扫描次数: {len(db.get("scans", []))}')
    print()
    print(f'  按状态:')
    for s, c in sorted(status_counts.items()):
        print(f'    {s}: {c}')
    print()
    print(f'  按严重程度:')
    for s in ['critical', 'major', 'minor', 'suggestion']:
        print(f'    {s}: {sev_counts.get(s, 0)}')
