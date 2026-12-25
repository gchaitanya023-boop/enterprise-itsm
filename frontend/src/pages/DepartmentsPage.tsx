import NameList from '../components/NameList'

export default function DepartmentsPage() {
  return (
    <div className="max-w-2xl p-6 sm:p-10">
      <h1 className="text-3xl">Departments</h1>
      <NameList
        path="/departments"
        newLabel="New department"
        empty="No departments yet. Add the first one above."
      />
    </div>
  )
}
