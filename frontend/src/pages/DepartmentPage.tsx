import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../api/client'
import { getErrorMessage } from '../utils/errors'
import Loading from '../components/ui/Loading'

interface DeptRole {
  key: string
  role: string
  goal: string
  tools: { name: string; description: string }[]
}

interface DeptOverview {
  roles: DeptRole[]
  periods: { id: number; name: string; status: string }[]
  journal_count: number
  recent_journals: { journal_number: string; entry_date: string; description: string; total_debit: number }[]
}

const QUICK_TASKS = [
  { key: 'cashflow', label: '这个月现金够发工资吗', q: '这个月现金够发工资吗' },
  { key: 'closing', label: '上季度的账结了吗', q: '上季度的账结了吗' },
  { key: 'anomaly', label: '查一下最近有没有异常大额支出', q: '查一下最近有没有异常大额支出' },
  { key: 'tax', label: '这个月要交多少税', q: '按本月销售额 100 万、利润 20 万测算要交多少税' },
  { key: 'cost', label: '这个月花了多少', q: '这个月费用和成本明细是多少' },
  { key: 'stock', label: '看看公司股价', q: '查一下最新股价行情' },
]

export default function DepartmentPage() {
  const { t } = useTranslation('common')
  const navigate = useNavigate()
  const [overview, setOverview] = useState<DeptOverview | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/department/overview')
      .then((r) => setOverview(r.data.data))
      .catch((err) => setError(getErrorMessage(err, '部门概览加载失败')))
  }, [])

  if (error) {
    return <div className="container"><div className="error-banner">{error}</div></div>
  }
  if (!overview) return <Loading />

  return (
    <div className="container">
      <div className="page-header">
        <h1>{t('department.title')}</h1>
        <p className="page-subtitle">{t('department.subtitle')}</p>
      </div>

      <section className="dept-section">
        <h2>{t('department.team')}</h2>
        <div className="dept-roles">
          {overview.roles.map((role) => (
            <div key={role.key} className="dept-role-card">
              <div className="dept-role-name">{role.role}</div>
              <div className="dept-role-goal">{role.goal}</div>
              <div className="dept-role-tools">
                {role.tools.map((tool) => (
                  <span key={tool.name} className="dept-tool-chip" title={tool.description}>
                    {tool.name}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="dept-section">
        <h2>{t('department.quickTasks')}</h2>
        <div className="dept-quick-grid">
          {QUICK_TASKS.map((task) => (
            <button
              key={task.key}
              type="button"
              className="dept-quick-btn"
              onClick={() => navigate(`/agent?question=${encodeURIComponent(task.q)}`)}
            >
              {task.label}
            </button>
          ))}
        </div>
      </section>

      <section className="dept-section">
        <h2>{t('department.status')}</h2>
        <div className="dept-status-grid">
          <div className="dept-stat">
            <div className="dept-stat-value">{overview.journal_count}</div>
            <div className="dept-stat-label">{t('department.journalCount')}</div>
          </div>
          {overview.periods.map((p) => (
            <div key={p.id} className="dept-stat">
              <div className="dept-stat-value">{p.name}</div>
              <div className="dept-stat-label">{p.status === 'closed' ? t('department.closed') : t('department.open')}</div>
            </div>
          ))}
        </div>
      </section>

      {overview.recent_journals.length > 0 && (
        <section className="dept-section">
          <h2>{t('department.recentJournals')}</h2>
          <table className="md-table">
            <thead>
              <tr>
                <th>{t('department.journalNumber')}</th>
                <th>{t('department.entryDate')}</th>
                <th>{t('department.description')}</th>
                <th>{t('department.amount')}</th>
              </tr>
            </thead>
            <tbody>
              {overview.recent_journals.map((j) => (
                <tr key={j.journal_number}>
                  <td>{j.journal_number}</td>
                  <td>{j.entry_date.slice(0, 10)}</td>
                  <td>{j.description || '—'}</td>
                  <td>{j.total_debit.toLocaleString('zh-CN')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  )
}
