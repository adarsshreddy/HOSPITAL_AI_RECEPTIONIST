import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  ArrowUpRight,
  Bot,
  CalendarDays,
  CalendarPlus,
  Check,
  ChevronDown,
  Clock3,
  HeartPulse,
  LayoutDashboard,
  Menu,
  MessageCircle,
  MoreHorizontal,
  Search,
  Send,
  ShieldCheck,
  Stethoscope,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import api, { getErrorMessage } from "./api";

const navigation = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "chat", label: "AI Receptionist", icon: Bot },
  { id: "patients", label: "Patients", icon: Users },
  { id: "doctors", label: "Doctors", icon: Stethoscope },
  { id: "appointments", label: "Appointments", icon: CalendarDays },
  { id: "history", label: "Appointment history", icon: Clock3 },
  { id: "hospital", label: "Hospital information", icon: HeartPulse },
];

const titles = Object.fromEntries(navigation.map(({ id, label }) => [id, label]));
function toLocalDateString(value) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

const today = toLocalDateString(new Date());
const tomorrowDate = new Date();
tomorrowDate.setDate(tomorrowDate.getDate() + 1);
const tomorrow = toLocalDateString(tomorrowDate);

function formatDate(value) {
  if (!value) return "—";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function formatTime(value) {
  if (!value) return "—";
  const [hours, minutes] = value.slice(0, 5).split(":").map(Number);
  return new Date(2000, 0, 1, hours, minutes).toLocaleTimeString("en", {
    hour: "numeric",
    minute: "2-digit",
  });
}

function isUpcoming(appointment) {
  return appointment.status?.toLowerCase() === "scheduled" &&
    appointment.appointment_date >= today;
}

function StatusBadge({ status }) {
  const normalized = (status || "unknown").toLowerCase();
  return <span className={`status-badge status-${normalized}`}>{status || "Unknown"}</span>;
}

function EmptyState({ title, description }) {
  return (
    <div className="empty-state">
      <div className="empty-icon"><Activity size={20} /></div>
      <strong>{title}</strong>
      <span>{description}</span>
    </div>
  );
}

function App() {
  const [activePage, setActivePage] = useState("dashboard");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [patients, setPatients] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [appointments, setAppointments] = useState([]);
  const [hospitalInfo, setHospitalInfo] = useState([]);
  const [availability, setAvailability] = useState({});
  const [availabilityErrors, setAvailabilityErrors] = useState({});
  const [pageLoading, setPageLoading] = useState(true);
  const [pageError, setPageError] = useState("");
  const [notice, setNotice] = useState(null);
  const [noticeKind, setNoticeKind] = useState("success");
  const [noticeTimer, setNoticeTimer] = useState(null);

  const showNotice = useCallback((message, kind = "success") => {
    setNotice(message);
    setNoticeKind(kind);
    if (noticeTimer) window.clearTimeout(noticeTimer);
    setNoticeTimer(window.setTimeout(() => setNotice(null), 4200));
  }, [noticeTimer]);

  const loadData = useCallback(async () => {
    setPageLoading(true);
    setPageError("");
    try {
      const [patientResult, doctorResult, appointmentResult, infoResult] =
        await Promise.all([
          api.get("/patients/"),
          api.get("/doctors/"),
          api.get("/appointments/"),
          api.get("/hospital-info/"),
        ]);
      setPatients(patientResult.data);
      setDoctors(doctorResult.data);
      setAppointments(appointmentResult.data);
      setHospitalInfo(infoResult.data);
    } catch (error) {
      setPageError(getErrorMessage(error));
    } finally {
      setPageLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    let active = true;
    async function loadAvailability() {
      const pairs = await Promise.all(
        doctors.map(async (doctor) => {
          try {
            const response = await api.get(`/doctor-availability/${doctor.doctor_id}`);
            return [doctor.doctor_id, { records: response.data, error: "" }];
          } catch (error) {
            return [doctor.doctor_id, { records: [], error: getErrorMessage(error) }];
          }
        }),
      );
      if (active) {
        setAvailability(Object.fromEntries(pairs.map(([id, result]) => [id, result.records])));
        setAvailabilityErrors(Object.fromEntries(pairs.filter(([, result]) => result.error).map(([id, result]) => [id, result.error])));
      }
    }
    if (doctors.length) loadAvailability();
    return () => { active = false; };
  }, [doctors]);

  const upcomingAppointments = useMemo(
    () => appointments.filter(isUpcoming).slice().sort((a, b) =>
      `${a.appointment_date} ${a.appointment_time}`.localeCompare(
        `${b.appointment_date} ${b.appointment_time}`,
      ),
    ),
    [appointments],
  );

  const changePage = (page) => {
    setActivePage(page);
    setMobileMenuOpen(false);
  };

  async function registerPatient(form) {
    const body = Object.fromEntries(new FormData(form).entries());
    body.age = Number(body.age);
    if (!body.email) delete body.email;
    try {
      const { data } = await api.post("/patients/", body);
      setPatients((current) => [...current, data]);
      form.reset();
      showNotice(`Patient ${data.patient_name} was registered.`);
    } catch (error) {
      showNotice(getErrorMessage(error), "error");
    }
  }

  async function bookAppointment(form) {
    const body = Object.fromEntries(new FormData(form).entries());
    body.patient_id = Number(body.patient_id);
    body.doctor_id = Number(body.doctor_id);
    const schedules = availability[body.doctor_id] || [];
    if (availabilityErrors[body.doctor_id]) {
      showNotice(`Could not load this doctor's availability: ${availabilityErrors[body.doctor_id]}`, "error");
      return;
    }
    const weekday = new Date(`${body.appointment_date}T00:00:00`).toLocaleDateString(
      "en-US",
      { weekday: "long" },
    );
    const validSchedule = schedules.some((schedule) =>
      schedule.is_available &&
      schedule.day_of_week.toLowerCase() === weekday.toLowerCase() &&
      body.appointment_time >= schedule.start_time.slice(0, 5) &&
      body.appointment_time < schedule.end_time.slice(0, 5),
    );
    if (!validSchedule) {
      showNotice(`The selected doctor has no matching working hours on ${weekday}.`, "error");
      return;
    }
    try {
      const { data } = await api.post("/appointments/", body);
      setAppointments((current) => [...current, data]);
      form.reset();
      showNotice(`Appointment #${data.appointment_id} was booked.`);
    } catch (error) {
      showNotice(getErrorMessage(error), "error");
    }
  }

  async function cancelAppointment(appointment) {
    const patient = patients.find((item) => item.patient_id === appointment.patient_id);
    if (!window.confirm(
      `Cancel appointment #${appointment.appointment_id} for ${patient?.patient_name || "this patient"}?`,
    )) return;
    try {
      const { data } = await api.post(`/appointments/${appointment.appointment_id}/cancel`, {
        patient_id: appointment.patient_id,
        confirmed: true,
      });
      setAppointments((current) => current.map((item) =>
        item.appointment_id === data.appointment_id ? data : item,
      ));
      showNotice(`Appointment #${data.appointment_id} was cancelled.`);
    } catch (error) {
      showNotice(getErrorMessage(error), "error");
    }
  }

  async function saveReschedule(appointment, form) {
    const body = Object.fromEntries(new FormData(form).entries());
    body.patient_id = appointment.patient_id;
    try {
      const { data } = await api.post(
        `/appointments/${appointment.appointment_id}/reschedule`,
        body,
      );
      setAppointments((current) => current.map((item) =>
        item.appointment_id === data.appointment_id ? data : item,
      ));
      showNotice(`Appointment #${data.appointment_id} was rescheduled.`);
      return true;
    } catch (error) {
      showNotice(getErrorMessage(error), "error");
      return false;
    }
  }

  let page;
  if (pageLoading) {
    page = <div className="loading-panel"><span className="spinner" /> Loading hospital records…</div>;
  } else if (pageError) {
    page = (
      <div className="error-panel">
        <strong>Couldn’t load hospital records</strong>
        <span>{pageError}</span>
        <button className="button button-primary" onClick={loadData}>Try again</button>
      </div>
    );
  } else {
    const shared = { patients, doctors, appointments, hospitalInfo, availability, availabilityErrors, showNotice, loadData };
    switch (activePage) {
      case "chat": page = <ChatPage patients={patients} showNotice={showNotice} />; break;
      case "patients": page = <PatientsPage {...shared} onRegister={registerPatient} />; break;
      case "doctors": page = <DoctorsPage {...shared} />; break;
      case "appointments":
        page = <AppointmentsPage {...shared} onBook={bookAppointment} onCancel={cancelAppointment} onReschedule={saveReschedule} />;
        break;
      case "history": page = <HistoryPage {...shared} />; break;
      case "hospital": page = <HospitalPage hospitalInfo={hospitalInfo} />; break;
      default:
        page = <DashboardPage
          {...shared}
          upcomingAppointments={upcomingAppointments}
          onNavigate={changePage}
        />;
    }
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileMenuOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><HeartPulse size={22} strokeWidth={2.2} /></div>
          <div><strong>Carepoint</strong><span>Hospital workspace</span></div>
          <button className="icon-button mobile-close" onClick={() => setMobileMenuOpen(false)} aria-label="Close menu"><X size={18} /></button>
        </div>
        <div className="sidebar-label">WORKSPACE</div>
        <nav className="sidebar-nav">
          {navigation.map(({ id, label, icon: Icon }) => (
            <button key={id} onClick={() => changePage(id)} className={`nav-item ${activePage === id ? "nav-active" : ""}`}>
              <Icon size={18} strokeWidth={1.8} /><span>{label}</span>
              {id === "chat" && <span className="nav-indicator" />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="support-card">
            <div className="support-icon"><ShieldCheck size={17} /></div>
            <div><strong>Patient-first care</strong><span>Secure admin workspace</span></div>
          </div>
          <div className="profile-row">
            <div className="profile-avatar">CR</div>
            <div className="profile-copy"><strong>Reception team</strong><span>Administrator</span></div>
            <MoreHorizontal size={19} className="profile-more" />
          </div>
        </div>
      </aside>

      {mobileMenuOpen && <button className="mobile-backdrop" onClick={() => setMobileMenuOpen(false)} aria-label="Close navigation" />}

      <main className="main-area">
        <header className="topbar">
          <button className="icon-button mobile-menu" onClick={() => setMobileMenuOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
          <div className="breadcrumb"><span>Workspace</span><span className="crumb-slash">/</span><strong>{titles[activePage]}</strong></div>
          <div className="topbar-actions">
            <div className="date-display"><CalendarDays size={16} /><span>{new Date().toLocaleDateString("en", { weekday: "short", month: "short", day: "numeric" })}</span></div>
            <button className="top-avatar" title="Reception team">CR</button>
          </div>
        </header>
        <div className="page-content">{page}</div>
      </main>
      {notice && <div className={`toast toast-${noticeKind}`} role="status">{noticeKind === "success" ? <Check size={18} /> : <Activity size={18} />}{notice}</div>}
    </div>
  );
}

function PageHeading({ eyebrow, title, description, action }) {
  return (
    <div className="page-heading">
      <div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>
      {action}
    </div>
  );
}

function DashboardPage({ patients, doctors, appointments, hospitalInfo, upcomingAppointments, onNavigate }) {
  const stats = [
    { label: "Total patients", value: patients.length, icon: Users, tone: "blue", change: "Registered records" },
    { label: "Medical team", value: doctors.length, icon: Stethoscope, tone: "violet", change: "Registered doctors" },
    { label: "Appointments", value: appointments.length, icon: CalendarDays, tone: "green", change: "All recorded statuses" },
    { label: "Upcoming", value: upcomingAppointments.length, icon: Activity, tone: "orange", change: "Scheduled from today" },
  ];
  return (
    <>
      <PageHeading       eyebrow={new Date().toLocaleDateString("en", { weekday: "long", month: "long", day: "numeric" }).toUpperCase()} title="Good day, team" description="Here’s an overview of your hospital reception activity." action={<button className="button button-primary" onClick={() => onNavigate("appointments")}><CalendarPlus size={17} /> New appointment</button>} />
      <section className="welcome-banner">
        <div className="welcome-copy">
          <div className="welcome-pill"><span /> RECEPTION OVERVIEW</div>
          <h2>Care that keeps<br />everything connected.</h2>
          <p>Manage patient records, coordinate appointments, and help visitors find the information they need.</p>
          <button className="welcome-link" onClick={() => onNavigate("chat")}>Open AI receptionist <ArrowUpRight size={15} /></button>
        </div>
        <div className="welcome-art" aria-hidden="true">
          <div className="orbit orbit-one" /><div className="orbit orbit-two" />
          <div className="art-cross"><span /><i /></div>
          <div className="art-card art-card-top"><div className="mini-avatar">+</div><span>Appointments<br /><strong>stay in sync</strong></span><Check size={15} /></div>
          <div className="art-card art-card-bottom"><div className="pulse-mark"><HeartPulse size={17} /></div><span>Patient support<br /><strong>always at hand</strong></span></div>
        </div>
      </section>
      <div className="section-title-row"><div><h2>At a glance</h2><p>Live totals from your records</p></div><button className="text-button" onClick={() => onNavigate("history")}>View history <ArrowUpRight size={15} /></button></div>
      <section className="stats-grid">
        {stats.map(({ label, value, icon: Icon, tone, change }) => (
          <article className="stat-card" key={label}>
            <div className="stat-top"><span className={`stat-icon icon-${tone}`}><Icon size={18} /></span><span className="stat-more"><MoreHorizontal size={18} /></span></div>
            <div className="stat-value">{value}</div><div className="stat-label">{label}</div><div className="stat-foot"><span className={`stat-dot dot-${tone}`} />{change}</div>
          </article>
        ))}
      </section>
      <section className="dashboard-lower">
        <div className="panel upcoming-panel">
          <div className="panel-heading"><div><h2>Upcoming appointments</h2><p>Scheduled appointments from today onward</p></div><button className="icon-button" onClick={() => onNavigate("appointments")} aria-label="View appointments"><ArrowUpRight size={18} /></button></div>
          {upcomingAppointments.length ? <AppointmentTable appointments={upcomingAppointments.slice(0, 5)} patients={patients} doctors={doctors} compact /> : <EmptyState title="Nothing scheduled yet" description="Upcoming appointments will appear here once they’re booked." />}
        </div>
        <div className="panel shortcuts-panel">
          <div className="panel-heading"><div><h2>Quick actions</h2><p>Jump into your daily work</p></div></div>
          <div className="shortcut-list">
            <button className="shortcut-item" onClick={() => onNavigate("patients")}><span className="shortcut-icon shortcut-blue"><UserPlus size={18} /></span><span><strong>Register a patient</strong><small>Add a patient record</small></span><ArrowUpRight size={16} /></button>
            <button className="shortcut-item" onClick={() => onNavigate("appointments")}><span className="shortcut-icon shortcut-green"><CalendarPlus size={18} /></span><span><strong>Book an appointment</strong><small>Choose a registered doctor</small></span><ArrowUpRight size={16} /></button>
            <button className="shortcut-item" onClick={() => onNavigate("chat")}><span className="shortcut-icon shortcut-violet"><MessageCircle size={18} /></span><span><strong>Ask the receptionist</strong><small>Get help with admin requests</small></span><ArrowUpRight size={16} /></button>
          </div>
          <div className="info-note"><HeartPulse size={16} /><span>{hospitalInfo.length ? `${hospitalInfo.length} verified hospital information record${hospitalInfo.length === 1 ? "" : "s"} available.` : "Hospital information hasn’t been entered yet."}</span></div>
        </div>
      </section>
    </>
  );
}

function AppointmentTable({ appointments, patients, doctors, compact = false, onCancel, onReschedule }) {
  return (
    <div className={`table-wrap ${compact ? "table-compact" : ""}`}>
      <table>
        <thead><tr><th>APPOINTMENT</th><th>PATIENT</th><th>DOCTOR</th><th>DATE & TIME</th><th>STATUS</th>{(onCancel || onReschedule) && <th />}</tr></thead>
        <tbody>
          {appointments.map((appointment) => {
            const patient = patients.find((item) => item.patient_id === appointment.patient_id);
            const doctor = doctors.find((item) => item.doctor_id === appointment.doctor_id);
            return (
              <tr key={appointment.appointment_id}>
                <td><span className="appointment-id">#{appointment.appointment_id}</span></td>
                <td><div className="table-person"><span className="person-avatar">{patient?.patient_name?.split(" ").map((part) => part[0]).slice(0, 2).join("") || "P"}</span><span>{patient?.patient_name || `Patient #${appointment.patient_id}`}</span></div></td>
                <td>{doctor?.doctor_name || `Doctor #${appointment.doctor_id}`}</td>
                <td><div>{formatDate(appointment.appointment_date)}</div><span className="muted-cell">{formatTime(appointment.appointment_time)}</span></td>
                <td><StatusBadge status={appointment.status} /></td>
                {(onCancel || onReschedule) && <td><div className="row-actions">
                  {onReschedule && appointment.status?.toLowerCase() === "scheduled" && <button className="small-action" onClick={() => onReschedule(appointment)}>Reschedule</button>}
                  {onCancel && appointment.status?.toLowerCase() === "scheduled" && <button className="small-action action-danger" onClick={() => onCancel(appointment)}>Cancel</button>}
                </div></td>}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function PatientsPage({ patients, appointments, onRegister }) {
  const [search, setSearch] = useState("");
  const rows = patients.filter((patient) =>
    `${patient.patient_name} ${patient.phone} ${patient.patient_id}`.toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <>
      <PageHeading eyebrow="PATIENT CARE" title="Patients" description="Register and review patient records." />
      <div className="two-column-layout patient-layout">
        <section className="panel form-panel">
          <div className="panel-heading"><div><h2>Register a patient</h2><p>Enter the patient's contact details.</p></div><span className="heading-icon"><UserPlus size={18} /></span></div>
          <form className="form-grid" onSubmit={(event) => { event.preventDefault(); onRegister(event.currentTarget); }}>
            <label className="field field-wide">Full name<input name="patient_name" minLength="2" maxLength="100" placeholder="Patient name" required /></label>
            <label className="field">Age<input name="age" type="number" min="0" max="120" placeholder="Age" required /></label>
            <label className="field">Gender<input name="gender" minLength="1" maxLength="20" placeholder="Gender" required /></label>
            <label className="field field-wide">Phone number<input name="phone" type="tel" minLength="10" maxLength="25" placeholder="+1 555 123 4567" required /></label>
            <label className="field field-wide">Email <span className="optional">(optional)</span><input name="email" type="email" maxLength="100" placeholder="name@example.com" /></label>
            <div className="form-actions field-wide"><span>Patient details are stored in the hospital database.</span><button className="button button-primary" type="submit"><UserPlus size={16} /> Register patient</button></div>
          </form>
        </section>
        <section className="panel records-panel">
          <div className="panel-heading"><div><h2>Patient records</h2><p>{patients.length} registered record{patients.length === 1 ? "" : "s"}</p></div><label className="search-field"><Search size={16} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search patients" /></label></div>
          {rows.length ? <div className="patient-list">{rows.map((patient, index) => {
            const count = appointments.filter((item) => item.patient_id === patient.patient_id).length;
            return <article className="patient-row" key={patient.patient_id}><div className={`patient-avatar avatar-${index % 5}`}>{patient.patient_name.split(" ").map((part) => part[0]).slice(0, 2).join("")}</div><div className="patient-main"><strong>{patient.patient_name}</strong><span>ID {patient.patient_id} · {patient.phone}</span></div><div className="patient-meta"><strong>{count}</strong><span>appointments</span></div><ChevronDown size={16} className="patient-chevron" /></article>;
          })}</div> : <EmptyState title="No patient records" description={search ? "Try a different search." : "Registered patients will show up here."} />}
        </section>
      </div>
    </>
  );
}

function DoctorsPage({ doctors, availability, availabilityErrors }) {
  return (
    <>
      <PageHeading eyebrow="MEDICAL TEAM" title="Doctors" description="Registered doctors and their recorded working hours." />
      <section className="doctor-grid">
        {doctors.map((doctor, index) => {
          const hours = availability[doctor.doctor_id] || [];
          const activeHours = hours.filter((item) => item.is_available);
          return <article className="doctor-card" key={doctor.doctor_id}>
            <div className="doctor-card-top"><div className={`doctor-avatar doctor-tone-${index % 4}`}>{doctor.doctor_name.split(" ").map((part) => part[0]).slice(0, 2).join("")}</div><span className="doctor-id">ID {doctor.doctor_id}</span></div>
            <h2>{doctor.doctor_name}</h2><p>{doctor.specialization || "Specialization not listed"}</p>
            <div className="doctor-divider" />
            <div className="availability-title"><Clock3 size={15} /><strong>Availability</strong></div>
            {activeHours.length ? <div className="availability-list">{activeHours.map((item) => <div key={item.availability_id || `${item.day_of_week}-${item.start_time}`}><span>{item.day_of_week}</span><span>{formatTime(item.start_time)} – {formatTime(item.end_time)}</span></div>)}</div> : <p className="availability-empty">{availabilityErrors[doctor.doctor_id] ? `Could not load availability: ${availabilityErrors[doctor.doctor_id]}` : "Availability hasn’t been recorded."}</p>}
            {doctor.phone && <div className="doctor-phone">{doctor.phone}</div>}
          </article>;
        })}
        {!doctors.length && <div className="panel full-width"><EmptyState title="No doctors registered" description="Doctor records from the backend will appear here." /></div>}
      </section>
    </>
  );
}

function AppointmentsPage({ patients, doctors, appointments, availability, onBook, onCancel, onReschedule }) {
  const [filter, setFilter] = useState("All");
  const [rescheduleTarget, setRescheduleTarget] = useState(null);
  const visible = filter === "All" ? appointments : appointments.filter((item) => item.status?.toLowerCase() === filter.toLowerCase());
  const doctorAvailability = (doctorId) => availability[doctorId] || [];
  return (
    <>
      <PageHeading eyebrow="SCHEDULING" title="Appointments" description="Book, reschedule, or cancel patient visits." />
      <section className="panel booking-panel">
        <div className="panel-heading"><div><h2>Book an appointment</h2><p>Only registered patients, doctors, and recorded availability can be selected.</p></div><span className="heading-icon"><CalendarPlus size={18} /></span></div>
        <form className="booking-form" onSubmit={(event) => { event.preventDefault(); onBook(event.currentTarget); }}>
          <label className="field">Patient<select name="patient_id" defaultValue="" required><option value="" disabled>Select patient</option>{patients.map((patient) => <option value={patient.patient_id} key={patient.patient_id}>{patient.patient_name} · ID {patient.patient_id}</option>)}</select></label>
          <label className="field">Doctor<select name="doctor_id" defaultValue="" required><option value="" disabled>Select doctor</option>{doctors.map((doctor) => <option value={doctor.doctor_id} key={doctor.doctor_id}>{doctor.doctor_name} · {doctor.specialization || "Specialization not listed"}</option>)}</select></label>
          <label className="field">Date<input name="appointment_date" type="date" min={tomorrow} required /></label>
          <label className="field">Time<input name="appointment_time" type="time" required /></label>
          <button className="button button-primary book-button" type="submit"><CalendarPlus size={16} /> Book visit</button>
        </form>
        <p className="form-hint"><ShieldCheck size={15} /> Booking is checked against the selected doctor’s registered day, working hours, and existing appointment times.</p>
      </section>
      <section className="panel appointment-list-panel">
        <div className="panel-heading"><div><h2>Appointment records</h2><p>{visible.length} record{visible.length === 1 ? "" : "s"} shown</p></div><select className="filter-select" value={filter} onChange={(event) => setFilter(event.target.value)}><option>All</option><option>Scheduled</option><option>Completed</option><option>Cancelled</option></select></div>
        {visible.length ? <AppointmentTable appointments={visible} patients={patients} doctors={doctors} onCancel={onCancel} onReschedule={(appointment) => setRescheduleTarget(appointment)} /> : <EmptyState title="No appointments found" description="Try another status or book a new appointment." />}
      </section>
      {rescheduleTarget && <RescheduleDialog appointment={rescheduleTarget} onClose={() => setRescheduleTarget(null)} onSave={async (form) => {
        const saved = await onReschedule(rescheduleTarget, form);
        if (saved) setRescheduleTarget(null);
      }} />}
      {doctors.length === 0 && <p className="inline-warning">No doctors are registered yet. The booking form will be available when doctor records exist.</p>}
    </>
  );
}

function RescheduleDialog({ appointment, onClose, onSave }) {
  const [newDate, setNewDate] = useState("");
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="reschedule-title">
        <div className="modal-heading"><div><span className="eyebrow">APPOINTMENT #{appointment.appointment_id}</span><h2 id="reschedule-title">Choose a new time</h2></div><button className="icon-button" onClick={onClose} aria-label="Close"><X size={18} /></button></div>
        <p className="modal-copy">The new date and time will be checked against the doctor’s registered schedule and existing appointments.</p>
        <form onSubmit={(event) => { event.preventDefault(); onSave(event.currentTarget); }}>
          <div className="form-grid"><label className="field field-wide">New date<input name="appointment_date" type="date" min={tomorrow} value={newDate} onChange={(event) => setNewDate(event.target.value)} required /></label><label className="field field-wide">New time<input name="appointment_time" type="time" required /></label></div>
          <div className="modal-actions"><button type="button" className="button button-secondary" onClick={onClose}>Keep current time</button><button type="submit" className="button button-primary">Confirm reschedule</button></div>
        </form>
      </section>
    </div>
  );
}

function HistoryPage({ patients, doctors, appointments }) {
  const [patientId, setPatientId] = useState("");
  const [status, setStatus] = useState("All");
  const [range, setRange] = useState("All dates");
  const rows = appointments.filter((appointment) => {
    const matchesPatient = !patientId || appointment.patient_id === Number(patientId);
    const matchesStatus = status === "All" || appointment.status?.toLowerCase() === status.toLowerCase();
    const matchesRange = range === "All dates" ||
      (range === "Upcoming" && isUpcoming(appointment)) ||
      (range === "Past" && appointment.appointment_date < today);
    return matchesPatient && matchesStatus && matchesRange;
  });
  return (
    <>
      <PageHeading eyebrow="RECORDS" title="Appointment history" description="Review scheduled, completed, cancelled, and upcoming visits." />
      <section className="panel history-panel">
        <div className="filter-row">
          <label className="field"><span>Patient</span><select value={patientId} onChange={(event) => setPatientId(event.target.value)}><option value="">All patients</option>{patients.map((patient) => <option key={patient.patient_id} value={patient.patient_id}>{patient.patient_name}</option>)}</select></label>
          <label className="field"><span>Status</span><select value={status} onChange={(event) => setStatus(event.target.value)}><option>All</option><option>Scheduled</option><option>Completed</option><option>Cancelled</option></select></label>
          <label className="field"><span>Date</span><select value={range} onChange={(event) => setRange(event.target.value)}><option>All dates</option><option>Upcoming</option><option>Past</option></select></label>
          <div className="history-count"><strong>{rows.length}</strong><span>matching visits</span></div>
        </div>
        {rows.length ? <AppointmentTable appointments={rows} patients={patients} doctors={doctors} /> : <EmptyState title="No matching visits" description="Adjust the filters or check back after appointments are created." />}
      </section>
    </>
  );
}

function HospitalPage({ hospitalInfo }) {
  const departments = [...new Set(hospitalInfo.map((item) => item.department).filter(Boolean))];
  const services = [...new Set(hospitalInfo.map((item) => item.service).filter(Boolean))];
  return (
    <>
      <PageHeading eyebrow="VERIFIED DETAILS" title="Hospital information" description="Information below comes only from records in the hospital database." />
      <section className="info-hero">
        <div className="info-hero-icon"><HeartPulse size={23} /></div>
        <div><span>HOSPITAL RECORDS</span><h2>Helpful details, kept up to date.</h2><p>Only verified information entered in the system is shown here. Missing details are intentionally left blank.</p></div>
        <div className="info-hero-stat"><strong>{hospitalInfo.length}</strong><span>database records</span></div>
      </section>
      {!hospitalInfo.length ? <section className="panel"><EmptyState title="Hospital information is unavailable" description="No hospital information records have been added to the database yet." /></section> : <>
        <div className="info-card-grid">
          <InfoCard title="Departments" count={departments.length} items={departments} description="Registered hospital departments" />
          <InfoCard title="Services" count={services.length} items={services} description="Registered hospital services" />
        </div>
        <section className="panel info-record-panel">
          <div className="panel-heading"><div><h2>Hospital details</h2><p>Available fields from registered records</p></div></div>
          <div className="details-grid">{hospitalInfo.map((record) => <article className="detail-card" key={record.info_id}>
            <div className="detail-hospital">{record.hospital_name}</div>
            <DetailLine label="Department" value={record.department} />
            <DetailLine label="Service" value={record.service} />
            <DetailLine label="Opening hours" value={record.opening_hours} />
            <DetailLine label="Address" value={record.address} />
            <DetailLine label="Contact" value={record.contact_number} />
          </article>)}</div>
        </section>
      </>}
    </>
  );
}

function InfoCard({ title, count, items, description }) {
  return <section className="panel info-list-card"><div className="info-list-head"><div className="info-list-icon"><HeartPulse size={17} /></div><span>{count} listed</span></div><h2>{title}</h2><p>{description}</p>{items.length ? <ul>{items.map((item) => <li key={item}><span />{item}</li>)}</ul> : <div className="unavailable-note">No {title.toLowerCase()} have been registered.</div>}</section>;
}

function DetailLine({ label, value }) {
  return <div className="detail-line"><span>{label}</span><strong>{value || "Not available"}</strong></div>;
}

function ChatPage({ patients, showNotice }) {
  const [patientId, setPatientId] = useState("");
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function loadHistory() {
      setHistoryLoading(true);
      setError("");
      try {
        const response = patientId
          ? await api.get(`/conversations/patient/${patientId}`)
          : { data: [] };
        if (active) setMessages(response.data.map((item) => ({
          id: item.conversation_id,
          user: item.message,
          reply: item.response,
        })));
      } catch (requestError) {
        if (active) setError(getErrorMessage(requestError));
      } finally {
        if (active) setHistoryLoading(false);
      }
    }
    loadHistory();
    return () => { active = false; };
  }, [patientId]);

  async function sendMessage(event) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || loading) return;
    setDraft("");
    setError("");
    setLoading(true);
    try {
      const { data } = await api.post("/chat", {
        message,
        patient_id: patientId ? Number(patientId) : null,
      });
      setMessages((current) => [...current, { id: data.conversation_id, user: message, reply: data.reply }]);
    } catch (requestError) {
      const messageText = getErrorMessage(requestError);
      setError(messageText);
      setDraft(message);
      showNotice(messageText, "error");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <PageHeading eyebrow="ADMINISTRATIVE SUPPORT" title="AI Receptionist" description="Ask about registered hospital information or start an appointment request." />
      <section className="chat-layout">
        <div className="panel chat-panel">
          <div className="chat-header"><div className="chat-agent-icon"><Bot size={20} /></div><div><strong>Hospital Receptionist</strong><span><i /> Ready to help with administrative questions</span></div><span className="chat-secure"><ShieldCheck size={15} /> Verified info only</span></div>
          <div className="chat-thread">
            {!messages.length && !historyLoading && <div className="chat-welcome"><div className="chat-welcome-icon"><MessageCircle size={22} /></div><h2>How can I help today?</h2><p>I can help with hospital information, registered doctors, appointments, and common administrative questions.</p><div className="suggestion-chips"><button onClick={() => setDraft("Show registered doctors")}>Show registered doctors</button><button onClick={() => setDraft("How do I book an appointment?")}>Booking process</button><button onClick={() => setDraft("Show hospital departments and services")}>Departments & services</button></div></div>}
            {historyLoading && <div className="chat-loading"><span className="spinner" /> Loading conversation history…</div>}
            {messages.map((item) => <div className="message-pair" key={item.id}><div className="message message-user">{item.user}</div><div className="message-assistant"><span className="assistant-mini"><Bot size={14} /></span><div className="message message-bot">{item.reply}</div></div></div>)}
            {loading && <div className="message-assistant"><span className="assistant-mini"><Bot size={14} /></span><div className="message message-bot typing"><i /><i /><i /></div></div>}
            {error && <div className="chat-error">{error}</div>}
          </div>
          <form className="chat-compose" onSubmit={sendMessage}>
            <textarea value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendMessage(event); } }} placeholder="Write your message…" rows="1" maxLength="2000" aria-label="Message" />
            <div className="compose-bottom"><span>For administrative help only · No medical advice</span><button className="send-button" type="submit" disabled={!draft.trim() || loading} aria-label="Send message"><Send size={17} /></button></div>
          </form>
        </div>
        <aside className="chat-sidebar">
          <section className="panel chat-patient-card"><div className="panel-heading"><div><h2>Patient context</h2><p>Optional for general questions</p></div><Users size={17} /></div>
            <label className="field">Select patient<select value={patientId} onChange={(event) => setPatientId(event.target.value)}><option value="">General inquiry</option>{patients.map((patient) => <option key={patient.patient_id} value={patient.patient_id}>{patient.patient_name} · ID {patient.patient_id}</option>)}</select></label>
            <p className="context-note"><ShieldCheck size={15} /> Patient-linked chat history is loaded when a patient is selected.</p>
          </section>
          <section className="panel chat-help-card"><div className="chat-help-icon"><Activity size={17} /></div><h3>Reception support</h3><p>This assistant handles general hospital administration and appointment requests. It does not provide diagnosis or treatment advice.</p></section>
        </aside>
      </section>
    </>
  );
}

export default App;
