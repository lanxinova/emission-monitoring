import { useEffect, useState } from 'react'
import { Alert, Button, Card, Form, Input, InputNumber, Select, Space, Table, message } from 'antd'
import api from '../api'
import { canAnalyze, useAuthStore } from '../stores/auth'
import type { ApiResponse, PaginatedResponse } from '../types'

const labels: Record<string, string> = {
  DESULFURIZATION: '脱硫化学监督', WASTEWATER: '废水化验',
  SLURRY_PH: '浆液 pH', CHLORIDE: '氯离子', PH: 'pH',
  COD: '化学需氧量', SUSPENDED_SOLIDS: '悬浮物',
}
type Catalog = Record<string, Record<string, string>>
interface Sample {
  sample_id: string
  sample_point: string
  sampled_at: string
  category: string
  analyte: string
  value: number
  source_ref: string
}
interface Result extends Sample {
  id: number
  unit: string
  recorded_username: string
  recorded_at: string
}
const required = [{ required: true }]
const options = (keys: string[]) => keys.map(value => ({ value, label: labels[value] }))
const localTime = (value: string) => new Date(value).toLocaleString()

export default function ChemistryLab() {
  const role = useAuthStore(s => s.role)
  const [form] = Form.useForm<Sample>()
  const category = Form.useWatch('category', form)
  const analyte = Form.useWatch('analyte', form)
  const [catalog, setCatalog] = useState<Catalog>({})
  const [records, setRecords] = useState<Result[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [refresh, setRefresh] = useState(0)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    api.get<unknown, ApiResponse<Catalog>>('/chemistry-lab/catalog')
      .then(r => setCatalog(r.data)).catch(() => message.error('化验指标加载失败'))
  }, [])
  useEffect(() => {
    let active = true
    api.get<unknown, ApiResponse<PaginatedResponse<Result>>>('/chemistry-lab', { params: { page } })
      .then(r => { if (active) { setRecords(r.data.items); setTotal(r.data.total); setError('') } })
      .catch(() => { if (active) setError('化验台账加载失败') })
    return () => { active = false }
  }, [page, refresh])
  async function save(values: Sample) {
    setSaving(true)
    try {
      await api.post('/chemistry-lab', {
        ...values, sampled_at: new Date(values.sampled_at).toISOString(),
        unit: catalog[category][analyte], source: 'MANUAL_LAB',
      })
      form.resetFields()
      setPage(1)
      setRefresh(n => n + 1)
      message.success('已登记化验结果')
    } catch (err) {
      const detail = (err as { detail?: unknown }).detail
      message.error(typeof detail === 'string' ? detail : '登记失败，请核对时间、样品编号与测量值')
    } finally { setSaving(false) }
  }
  return <Space direction="vertical" style={{ width: '100%' }}>
    {canAnalyze(role) && <Card title="登记离线模拟化验">
      <Form form={form} layout="inline" onFinish={save}>
        <Form.Item name="category" label="类别" rules={required}><Select style={{ width: 145 }}
          options={options(Object.keys(catalog))} onChange={() => form.resetFields(['analyte'])} /></Form.Item>
        <Form.Item name="analyte" label="指标" rules={required}><Select style={{ width: 145 }}
          options={options(Object.keys(catalog[category] || {}))} /></Form.Item>
        <Form.Item name="value" label={catalog[category]?.[analyte] || '测量值'} rules={required}>
          <InputNumber min={0} max={catalog[category]?.[analyte] === 'pH' ? 14 : undefined} /></Form.Item>
        <Form.Item name="sample_id" label="样品编号" rules={[...required, { pattern: /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/ }]}><Input /></Form.Item>
        <Form.Item name="sample_point" label="采样点" rules={required}><Input maxLength={100} /></Form.Item>
        <Form.Item name="sampled_at" label="采样时间（本地）" rules={required}><Input type="datetime-local" /></Form.Item>
        <Form.Item name="source_ref" label="模拟化验单号" rules={required}><Input maxLength={100} /></Form.Item>
        <Button type="primary" htmlType="submit" loading={saving}>登记</Button>
      </Form>
    </Card>}
    <Card title="离线模拟化验台账">
      {error && <Alert type="error" message={error} action={<Button onClick={() => setRefresh(n => n + 1)}>重试</Button>} />}
      <Table rowKey="id" dataSource={records} scroll={{ x: 1000 }}
        pagination={{ current: page, total, pageSize: 20, showSizeChanger: false, onChange: setPage }}
        columns={[
          { title: '样品编号', dataIndex: 'sample_id' }, { title: '采样点', dataIndex: 'sample_point' },
          { title: '采样时间', dataIndex: 'sampled_at', render: localTime },
          { title: '类别', dataIndex: 'category', render: k => labels[k] },
          { title: '指标', dataIndex: 'analyte', render: k => labels[k] },
          { title: '结果', render: (_, row) => row.value + ' ' + row.unit },
          { title: '化验单号', dataIndex: 'source_ref' }, { title: '录入人', dataIndex: 'recorded_username' },
          { title: '登记时间', dataIndex: 'recorded_at', render: localTime },
        ]} />
    </Card>
  </Space>
}
