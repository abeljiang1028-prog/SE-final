const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'];
const SLOTS = [
  '08:10-09:00',
  '09:10-10:00',
  '10:10-11:00',
  '11:10-12:00',
  '13:30-14:20',
  '14:30-15:20',
  '15:30-16:20',
  '16:30-17:20',
  '17:30-18:20',
  '18:30-19:20'
];

// 由後端登入 session 取得目前登入使用者姓名與角色
const LOGGED_IN_USER = window.SCHEDULING_USER || { name: '王老師', role: 'teacher' };
const CURRENT_TEACHER_NAME = LOGGED_IN_USER.name || '王老師';
const IS_ADMIN_USER = LOGGED_IN_USER.role === 'admin';

const PAGE_MODE = window.SCHEDULING_MODE === 'admin' ? 'admin' : 'teacher';
let currentMode = (PAGE_MODE === 'admin' && IS_ADMIN_USER) ? 'admin' : 'teacher';
let currentRoomFilter = 'ALL';

let courses = JSON.parse(localStorage.getItem('ncnu_im_courses')) || [];

document.addEventListener('DOMContentLoaded', function () {
  setMode(currentMode);
});

function saveData() {
  localStorage.setItem('ncnu_im_courses', JSON.stringify(courses));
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
    if (listTitle) listTitle.textContent = '全系所有課程清單';
    if (dragHint) dragHint.innerHTML = '💡 <strong>管理員功能：</strong>可用滑鼠拖曳下方課程卡片至其他格子修改日期與時段';
  } else {
    if (teacherGroup) teacherGroup.classList.add('d-none');
    if (listTitle) listTitle.textContent = `我的排課清單（${CURRENT_TEACHER_NAME}）`;
    if (dragHint) dragHint.textContent = '檢視目前管院所有已登記之課程時段';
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
      if (a.day === b.day && a.slot === b.slot) {
        if (a.room === b.room || a.teacher === b.teacher) {
          conflictSet.add(a.id);
          conflictSet.add(b.id);
        }
      }
    }
  }
  return conflictSet;
}

function saveCourse() {
  const id = document.getElementById('edit-id').value;
  const name = document.getElementById('c-name').value.trim();
  const day = document.getElementById('c-day').value;
  const slot = document.getElementById('c-slot').value;
  const room = document.getElementById('c-room').value;
  const teacher = currentMode === 'admin'
    ? document.getElementById('c-teacher').value.trim()
    : CURRENT_TEACHER_NAME;

  if (!name) {
    alert('請輸入課程名稱！');
    return;
  }

  if (currentMode === 'admin' && !teacher) {
    alert('請輸入授課老師姓名！');
    return;
  }

  if (id) {
    const idx = courses.findIndex(c => c.id == id);
    if (idx > -1) {
      if (currentMode !== 'admin' && courses[idx].teacher !== CURRENT_TEACHER_NAME) {
        alert('只能調整自己的課程！');
        return;
      }
      courses[idx] = { id: Number(id), name, teacher, day, slot, room };
    }
  } else {
    courses.push({ id: Date.now(), name, teacher, day, slot, room });
  }

  saveData();
  resetForm();
  renderAll();
}

function editCourse(id) {
  const c = courses.find(item => item.id === id);
  if (!c) return;
  if (currentMode !== 'admin' && c.teacher !== CURRENT_TEACHER_NAME) {
    alert('只能調整自己的課程！');
    return;
  }
  document.getElementById('form-title').textContent = '修改排課資料';
  document.getElementById('edit-id').value = c.id;
  document.getElementById('c-name').value = c.name;
  const teacherInput = document.getElementById('c-teacher');
  if (teacherInput) teacherInput.value = c.teacher;
  document.getElementById('c-day').value = c.day;
  document.getElementById('c-slot').value = c.slot;
  document.getElementById('c-room').value = c.room;
  document.getElementById('cancel-edit-btn').classList.remove('d-none');
}

function deleteCourse(id) {
  const c = courses.find(item => item.id === id);
  if (!c) return;
  if (currentMode !== 'admin' && c.teacher !== CURRENT_TEACHER_NAME) {
    alert('只能刪除自己的課程！');
    return;
  }
  if (!confirm('確定要刪除此筆排課嗎？')) return;
  courses = courses.filter(item => item.id !== id);
  saveData();
  renderAll();
}

function resetForm() {
  document.getElementById('form-title').textContent = '登記排課志願';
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
    : courses.filter(c => c.teacher === CURRENT_TEACHER_NAME);

  if (currentMode === 'admin' && conflicts.size > 0) {
    summary.textContent = `發現 ${conflicts.size} 筆時間或教室衝突課程`;
    summary.classList.remove('d-none');
  } else {
    summary.classList.add('d-none');
  }

  const dayMap = { Mon: '一', Tue: '二', Wed: '三', Thu: '四', Fri: '五' };

  if (visibleCourses.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">目前尚無排課資料</td></tr>`;
    return;
  }

  visibleCourses.forEach(c => {
    const isConflict = conflicts.has(c.id);
    const tr = document.createElement('tr');
    if (isConflict) {
      tr.classList.add('row-conflict');
    }

    tr.innerHTML = `
      <td><strong>${escapeHtml(c.name)}</strong></td>
      <td>${escapeHtml(c.teacher)}</td>
      <td>星期${dayMap[c.day]} ${escapeHtml(c.slot)}</td>
      <td>${escapeHtml(c.room)}</td>
      <td>${isConflict ? '<span class="status-conflict">時間/教室衝突</span>' : '<span class="status-ok">正常</span>'}</td>
      <td class="text-nowrap">
        <button type="button" class="btn btn-sm btn-outline-primary me-1" onclick="editCourse(${c.id})">修改</button>
        <button type="button" class="btn btn-sm btn-outline-danger" onclick="deleteCourse(${c.id})">刪除</button>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function renderCalendar(conflicts) {
  const tbody = document.getElementById('calendar-body');
  tbody.innerHTML = '';

  SLOTS.forEach(slot => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td class="time-col">${escapeHtml(slot)}</td>`;

    DAYS.forEach(day => {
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
          const target = courses.find(c => c.id === courseId);
          if (target) {
            target.day = day;
            target.slot = slot;
            saveData();
            renderAll();
          }
        };
      }

      const cellCourses = courses.filter(c => {
        const matchTime = c.day === day && c.slot === slot;
        let matchRoom = true;

        if (currentRoomFilter === 'FLOOR_B1') {
          matchRoom = c.room.startsWith('管B');
        } else if (currentRoomFilter.startsWith('FLOOR_')) {
          const floorNum = currentRoomFilter.replace('FLOOR_', '');
          matchRoom = c.room.startsWith('管' + floorNum);
        } else if (currentRoomFilter.startsWith('EXACT_')) {
          const targetRoom = currentRoomFilter.replace('EXACT_', '');
          matchRoom = c.room === targetRoom;
        }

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