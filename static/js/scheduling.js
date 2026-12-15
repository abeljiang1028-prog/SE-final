const DAY_LABELS = {Mon: '星期一', Tue: '星期二', Wed: '星期三', Thu: '星期四', Fri: '星期五'};
// 由後端登入 session 取得目前登入使用者姓名與角色
const LOGGED_IN_USER = window.SCHEDULING_USER;
const CURRENT_TEACHER_NAME = LOGGED_IN_USER.name;
const IS_ADMIN_USER = LOGGED_IN_USER.role === 'admin';

const PAGE_MODE = window.SCHEDULING_MODE === 'admin' ? 'admin' : 'teacher';
let currentMode = (PAGE_MODE === 'admin' && IS_ADMIN_USER) ? 'admin' : 'teacher';
let currentRoomFilter = 'ALL';

let courses = [];
let periods = [];
let saving = false;

document.addEventListener('DOMContentLoaded', async function () {
  if (await loadSchedule()) setMode(currentMode);
});

function setScheduleStatus(message, failure = false) {
  const status = document.getElementById('scheduling-status');
  status.hidden = !message;
  status.className = failure ? 'alert alert-danger' : 'alert alert-secondary';
  status.textContent = message ? ui(message) : '';
}

function fillSelect(id, options) {
  const select = document.getElementById(id);
  if (!select) return;
  const previous = select.value;
  select.replaceChildren(...options.map(([value, label]) => new Option(label, value)));
  if (options.some(([value]) => String(value) === previous)) select.value = previous;
}

async function scheduleRequest(path, options = {}) {
  const response = await fetch('/api/scheduling' + path, {cache: 'no-store', ...options});
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : '請確認排課欄位是否正確');
  }
  return data;
}

async function loadSchedule() {
  try {
    const data = await scheduleRequest('');
    courses = data.courses;
    periods = data.periods;
    const rooms = data.rooms.map(room => [room.id, room.code + ' · ' + ui(room.name)]);
    fillSelect('c-room', rooms);
    fillSelect('room-filter-select', [['', ui('指定教室')], ...rooms]);
    fillSelect('c-slot', periods.map(period => [period.period_no, period.label]));
    fillSelect('c-teacher', [['', ui('選擇教師帳號')],
      ...data.teachers.map(teacher => [teacher.id, teacher.name + ' (' + teacher.username + ')'])]);
    document.getElementById('save-course-btn').disabled = !rooms.length
      || !periods.length || (IS_ADMIN_USER && !data.teachers.length);
    setScheduleStatus(IS_ADMIN_USER && !data.teachers.length ? '目前沒有已核准的教師帳號' : '');
    renderAll();
    return true;
  } catch (error) {
    setScheduleStatus(error.message, true);
    return false;
  }
}

async function changeCourse(method, path, values) {
  if (saving) return false;
  saving = true;
  try {
    await scheduleRequest(path, {
      method,
      ...(values ? {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(values)} : {}),
    });
    await loadSchedule();
    return true;
  } catch (error) {
    setScheduleStatus(error.message, true);
    return false;
  } finally {
    saving = false;
  }
}

function escapeHtml(text) {
  if (typeof uiEscape === 'function') return uiEscape(text);
  return String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function setMode(mode) {
  if (mode === 'admin' && !IS_ADMIN_USER) {
    mode = 'teacher';
  }
  currentMode = mode;

  const teacherTab = document.getElementById('tab-teacher');
  const adminTab = document.getElementById('tab-admin');
  if (teacherTab) teacherTab.classList.toggle('active', mode === 'teacher');
  if (adminTab) adminTab.classList.toggle('active', mode === 'admin');

  const teacherGroup = document.getElementById('teacher-select-group');
  const listTitle = document.getElementById('list-title');
  const dragHint = document.getElementById('drag-hint');

  if (mode === 'admin') {
    if (teacherGroup) teacherGroup.classList.remove('d-none');
    if (listTitle) listTitle.textContent = ui('全系所有課程清單');
    if (dragHint) dragHint.textContent = ui('拖曳課程卡片即可調整星期與時段');
  } else {
    if (teacherGroup) teacherGroup.classList.add('d-none');
    if (listTitle) listTitle.textContent = ui('我的排課清單（{name}）', {name: CURRENT_TEACHER_NAME});
    if (dragHint) dragHint.textContent = ui('檢視目前管院所有已登記之課程時段');
  }

  resetForm();
  renderAll();
}

function filterCalendarRoom(roomKeyword, btnElement) {
  currentRoomFilter = roomKeyword;
  document.querySelectorAll('.pill').forEach(btn => btn.classList.remove('active'));
  if (btnElement) btnElement.classList.add('active');
  // 點擊樓層按鈕時，重置右側的單一教室下拉選單
  const exactSelect = document.getElementById('room-filter-select');
  if (exactSelect) exactSelect.value = '';
  renderCalendar(getConflictIds());
}

function filterCalendarByExactRoom(roomName) {
  if (!roomName) {
    // 若選回預設提示，則切回「全部教室」
    const allBtn = document.querySelector('.pill');
    filterCalendarRoom('ALL', allBtn);
    return;
  }
  currentRoomFilter = 'EXACT_' + roomName;
  document.querySelectorAll('.pill').forEach(btn => btn.classList.remove('active'));
  renderCalendar(getConflictIds());
}

function getConflictIds() {
  const conflictSet = new Set();
  for (let i = 0; i < courses.length; i++) {
    for (let j = i + 1; j < courses.length; j++) {
      const a = courses[i];
      const b = courses[j];
      if (a.day === b.day && a.period_no === b.period_no) {
        if (a.room_id === b.room_id || a.teacher_id === b.teacher_id) {
          conflictSet.add(a.id);
          conflictSet.add(b.id);
        }
      }
    }
  }
  return conflictSet;
}

async function saveCourse() {
  const id = document.getElementById('edit-id').value;
  const name = document.getElementById('c-name').value.trim();
  const day = document.getElementById('c-day').value;
  const period_no = Number(document.getElementById('c-slot').value);
  const room_id = Number(document.getElementById('c-room').value);
  const teacher_id = IS_ADMIN_USER ? Number(document.getElementById('c-teacher').value) : null;

  if (!name) {
    setScheduleStatus('請輸入課程名稱', true);
    return;
  }
  if (IS_ADMIN_USER && !teacher_id) {
    setScheduleStatus('請選擇授課教師', true);
    return;
  }
  const path = '/courses' + (id ? '/' + encodeURIComponent(id) : '');
  if (await changeCourse(id ? 'PUT' : 'POST', path, {name, day, period_no, room_id, teacher_id})) resetForm();
}

function editCourse(id) {
  const c = courses.find(item => item.id === id);
  if (!c) return;
  if (currentMode !== 'admin' && c.teacher_id !== LOGGED_IN_USER.id) {
    alert(ui('只能調整自己的課程！'));
    return;
  }
  document.getElementById('form-title').textContent = ui('修改排課資料');
  document.getElementById('edit-id').value = c.id;
  document.getElementById('c-name').value = c.name;
  const teacherInput = document.getElementById('c-teacher');
  if (teacherInput) teacherInput.value = c.teacher_id;
  document.getElementById('c-day').value = c.day;
  document.getElementById('c-slot').value = c.period_no;
  document.getElementById('c-room').value = c.room_id;
  document.getElementById('cancel-edit-btn').classList.remove('d-none');
}

async function deleteCourse(id) {
  const c = courses.find(item => item.id === id);
  if (!c) return;
  if (currentMode !== 'admin' && c.teacher_id !== LOGGED_IN_USER.id) {
    alert(ui('只能刪除自己的課程！'));
    return;
  }
  if (!confirm(ui('確定要刪除此筆排課嗎？'))) return;
  if (await changeCourse('DELETE', '/courses/' + id)) resetForm();
}

function resetForm() {
  document.getElementById('form-title').textContent = ui('登記排課志願');
  document.getElementById('edit-id').value = '';
  document.getElementById('c-name').value = '';
  const teacherInput = document.getElementById('c-teacher');
  if (teacherInput) teacherInput.value = '';
  document.getElementById('cancel-edit-btn').classList.add('d-none');
}

function renderAll() {
  const conflicts = getConflictIds();
  renderList(conflicts);
  renderCalendar(conflicts);
}

function renderList(conflicts) {
  const tbody = document.getElementById('course-list-body');
  const summary = document.getElementById('conflict-summary');
  tbody.innerHTML = '';

  const visibleCourses = currentMode === 'admin'
    ? courses
    : courses.filter(c => c.teacher_id === LOGGED_IN_USER.id);

  if (currentMode === 'admin' && conflicts.size > 0) {
    summary.textContent = ui('排課衝突共 {count} 筆', {count: conflicts.size});
    summary.classList.remove('d-none');
  } else {
    summary.classList.add('d-none');
  }

  if (visibleCourses.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">${escapeHtml(ui('目前尚無排課資料'))}</td></tr>`;
    return;
  }

  visibleCourses.forEach(c => {
    const isConflict = conflicts.has(c.id);
    const tr = document.createElement('tr');
    if (isConflict) {
      tr.classList.add('row-conflict');
    }
    const statusClass = isConflict ? 'status-conflict' : 'status-ok';
    const statusLabel = ui(isConflict ? '時間/教室衝突' : '正常');

    tr.innerHTML = `
      <td><strong>${escapeHtml(c.name)}</strong></td>
      <td>${escapeHtml(c.teacher)}</td>
      <td>${escapeHtml(ui(DAY_LABELS[c.day]))} ${escapeHtml(periods.find(p => p.period_no === c.period_no)?.label)}</td>
      <td>${escapeHtml(c.room)}</td>
      <td><span class="${statusClass}">${escapeHtml(statusLabel)}</span></td>
      <td class="text-nowrap">
        <button type="button" class="btn btn-sm btn-outline-primary me-1" onclick="editCourse(${c.id})">${escapeHtml(ui('修改'))}</button>
        <button type="button" class="btn btn-sm btn-outline-danger" onclick="deleteCourse(${c.id})">${escapeHtml(ui('刪除'))}</button>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function renderCalendar(conflicts) {
  const tbody = document.getElementById('calendar-body');
  tbody.innerHTML = '';

  periods.forEach(({period_no, label}) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td class="time-col">${escapeHtml(label)}</td>`;

    Object.keys(DAY_LABELS).forEach(day => {
      const td = document.createElement('td');

      if (currentMode === 'admin') {
        td.ondragover = (e) => {
          e.preventDefault();
          td.classList.add('drag-over');
        };
        td.ondragleave = () => {
          td.classList.remove('drag-over');
        };
        td.ondrop = (e) => {
          e.preventDefault();
          td.classList.remove('drag-over');
          const courseId = Number(e.dataTransfer.getData('text/plain'));
          if (courses.some(c => c.id === courseId)) {
            changeCourse('PATCH', '/courses/' + courseId + '/time', {day, period_no});
          }
        };
      }

      const cellCourses = courses.filter(c => {
        const matchTime = c.day === day && c.period_no === period_no;
        const matchRoom = currentRoomFilter === 'ALL' || currentRoomFilter === 'EXACT_' + c.room_id
          || currentRoomFilter === 'FLOOR_' + c.floor;
        return matchTime && matchRoom;
      });

      cellCourses.forEach(c => {
        const card = document.createElement('div');
        card.className = 'course-card' + (conflicts.has(c.id) ? ' conflict' : '');
        card.innerHTML = `
          <div class="c-title">${escapeHtml(c.name)}</div>
          <div class="c-meta">${escapeHtml(c.teacher)} ・ ${escapeHtml(c.room)}</div>
        `;

        if (currentMode === 'admin') {
          card.draggable = true;
          card.ondragstart = (e) => {
            e.dataTransfer.setData('text/plain', c.id);
          };
        }

        td.appendChild(card);
      });

      tr.appendChild(td);
    });

    tbody.appendChild(tr);
  });
}
