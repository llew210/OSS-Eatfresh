(function () {
  const fileInput = document.getElementById('receipt-file');
  if (fileInput) {
    const preview = document.getElementById('preview');
    const uploadText = document.getElementById('upload-text');
    const analyzeBtn = document.getElementById('analyze-btn');

    fileInput.addEventListener('change', function () {
      const file = fileInput.files[0];
      if (!file) {
        preview.hidden = true;
        uploadText.hidden = false;
        analyzeBtn.disabled = true;
        return;
      }
      preview.src = URL.createObjectURL(file);  // 브라우저 안에서만 만드는 미리보기 주소
      preview.hidden = false;
      uploadText.hidden = true;
      analyzeBtn.disabled = false;
    });

    document.getElementById('upload-form').addEventListener('submit', function () {
      analyzeBtn.textContent = '분석 중...';  // OCR은 몇 초 걸릴 수 있음
      analyzeBtn.disabled = true;
    });
  }

  
  const list = document.getElementById('item-list');
  if (!list) return;

  const form = document.getElementById('review-form');
  const template = document.getElementById('row-template');
  const saveBtn = document.getElementById('save-btn');
  const status = document.getElementById('save-status');
  const normalizationRequests = new WeakMap();
  const normalizingRows = new Set();

  function validateQuantity(input) {
    const value = input.value.trim();

    const valid =
      /^\d+(?:\.\d+)?$/.test(value) &&
      Number.isFinite(Number(value)) &&
      Number(value) > 0;

    input.setCustomValidity(
      valid ? '' : '0보다 큰 숫자를 입력해 주세요.'
    );

    return valid;
  }

  function pendingCount() {
    return Array.from(list.querySelectorAll('.item')).filter(function (li) {
      return li.dataset.low === '1' && li.querySelector('[name=confirmed]').value !== '1';
    }).length;
  }

  function refresh() {
  const rows = list.querySelectorAll('.item').length;
  const pending = pendingCount();
  const normalizing = normalizingRows.size;

  saveBtn.disabled =
    rows === 0 ||
    pending > 0 ||
    normalizing > 0;

  status.classList.toggle('warn', pending > 0);

  if (rows === 0) {
    status.textContent = '등록할 품목이 없어요. 품목을 추가해 주세요.';

  } else if (normalizing > 0) {
    status.textContent = '식재료명을 확인하고 있어요.';

  } else if (pending > 0) {
    status.textContent =
      '확인이 필요한 품목 ' + pending + '개가 남아 있어요.';

  } else {
    status.textContent = '모든 품목을 확인했어요.';
  }
}

function updateBadge(li) {
  const badge = li.querySelector('.item-head .badge');
  const basis = li.querySelector('[name=quantity_basis]').value;
  const conf = li.querySelector('[name=conf]').value;
  const confirmed =
    li.querySelector('[name=confirmed]').value === '1';

  if (!badge) return;

  if (li.dataset.low === '1' && confirmed) {
    badge.className = 'badge ok';
    badge.textContent = '사용자 확인 완료';

  } else if (basis === 'package_reference') {
    badge.className = 'badge warn';
    badge.textContent = '확인 필요 · 기본 규격 추정';

  } else if (basis === 'purchase_count') {
    badge.className = 'badge warn';
    badge.textContent = '확인 필요 · 구매 개수 기준';

  } else if (li.dataset.low === '1') {
    badge.className = 'badge warn';
    badge.textContent = conf
      ? '확인 필요 · 신뢰도 ' + conf + '%'
      : '확인 필요';

  } else if (conf) {
    badge.className = 'badge ok';
    badge.textContent = '신뢰도 ' + conf + '%';

  } else {
    badge.className = 'badge muted';
    badge.textContent = '직접 입력';
  }
}

  function setConfirmed(li, on) {
    li.querySelector('[name=confirmed]').value = on ? '1' : '0';
    li.classList.toggle('confirmed', on);

    const box = li.querySelector('.confirm-box');
    if (box) box.checked = on;

    updateBadge(li);
  }

  function setQuantityBasis(li, basis) {
    const basisInput = li.querySelector('[name=quantity_basis]');
    const notice = li.querySelector('.quantity-estimate');

    basisInput.value = basis;

    const estimated = basis === 'package_reference';
    const purchaseCount = basis === 'purchase_count';
    const requiresReview = estimated || purchaseCount;

    if (notice) {
      notice.hidden = !requiresReview;

      if (purchaseCount) {
        notice.textContent =
          '구매한 상품의 개수입니다. 실제 식재료의 수량과 단위를 확인해 주세요.';

      } else if (estimated) {
        notice.textContent =
          '기본 포장 규격으로 추정된 수량입니다. 실제 상품의 수량을 확인해 주세요.';
      }
    }

    if (requiresReview) {
      li.dataset.low = '1';
      li.querySelector('[name=low]').value = '1';
      li.classList.add('needs-check');

      if (!li.querySelector('.confirm-box')) {
        const label = document.createElement('label');
        label.className = 'confirm';

        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.className = 'confirm-box';

        label.appendChild(checkbox);
        label.appendChild(
          document.createTextNode(
            ' 재료명과 수량이 맞는지 확인했어요'
          )
        );

        li.appendChild(label);
      }

      setConfirmed(li, false);
    }

    updateBadge(li);
  }

  function clearManualCandidates(li) {
    const area = li.querySelector('.manual-candidates');

    if (!area) return;

    area.replaceChildren();
    area.style.display = 'none';
  }

  function invalidateNormalization(li) {
    normalizationRequests.delete(li);
    normalizingRows.delete(li);
    clearManualCandidates(li);
  }

  function showManualCandidates(li, candidates) {
    clearManualCandidates(li);

    const area = li.querySelector('.manual-candidates');

    if (!area || candidates.length === 0) return;

    const title = document.createElement('span');

    title.className = 'sub';
    title.textContent = '직접 입력 추천 후보';

    area.appendChild(title);

    for (const candidate of candidates) {
      const button = document.createElement('button');

      button.type = 'button';
      button.className = 'chip';

      button.dataset.candidateType = 'manual';
      button.dataset.name = candidate.standard_name;

      if (candidate.match_type === 'partial') {
        button.textContent =
          candidate.standard_name + ' · 부분 일치';

      } else {
        const similarity =
          (candidate.similarity * 100).toFixed(2);

        button.textContent =
          candidate.standard_name +
          ' · 유사도 ' + similarity + '%';
      }

      area.appendChild(button);
    }

    area.style.display = 'flex';
  }

  async function normalizeManualInput(li) {
    const nameInput = li.querySelector('[name=name]');
    const originalValue = nameInput.value;
    const name = originalValue.trim();

    invalidateNormalization(li);

    if (!name) {
      refresh();
      return;
    }

    const requestToken = {};

    normalizationRequests.set(li, requestToken);
    normalizingRows.add(li);

    refresh();

    try {
      const response = await fetch('/api/normalize-name', {
        method: 'POST',

        headers: {
          'Content-Type': 'application/json'
        },

        body: JSON.stringify({
          name: name
        })
      });

      if (!response.ok) {
        throw new Error('식재료명 정규화 요청 실패');
      }

      const result = await response.json();

      if (
        !list.contains(li) ||
        normalizationRequests.get(li) !== requestToken ||
        nameInput.value !== originalValue
      ) {
        return;
      }

      if (
        result.match_type === 'exact' &&
        result.standard_name
      ) {
        nameInput.value = result.standard_name;
        saveDraft();  // 코드로 바꾼 값은 input 이벤트가 없으므로 직접 저장

      } else if (result.match_type === 'recommended') {
        showManualCandidates(li, result.candidates);
        saveDraft();  // 후보 버튼은 서버 응답 뒤에 생기므로 직접 저장
      }

    } catch (error) {
      if (normalizationRequests.get(li) === requestToken) {
        console.error('직접 입력 정규화 오류:', error);
      }

    } finally {
      if (normalizationRequests.get(li) === requestToken) {
        normalizationRequests.delete(li);
        normalizingRows.delete(li);

        refresh();
      }
    }
  }


  // ---------- 입력 임시 저장 (sessionStorage): 직접 입력 + 영수증 확인 화면 ----------
  const imageName = form.querySelector('[name=image]').value;
  const DRAFT_KEY = 'eatfresh:draft:' + (imageName || 'manual');  // 영수증마다 따로 저장
  const DRAFT_FIELDS = ['name', 'quantity', 'unit', 'expiry_date', 'quantity_basis',
    'low', 'confirmed', 'conf', 'raw_product_name'];
  const purchaseInput = form.querySelector('[name=purchase_date]');

  function saveDraft() {
    const items = Array.from(list.querySelectorAll('.item')).map(function (li) {
      const item = {};

      DRAFT_FIELDS.forEach(function (field) {
        item[field] = li.querySelector('[name=' + field + ']').value;
      });

      const chips = li.querySelector('.candidates:not(.manual-candidates)');
      item.chips = chips ? chips.outerHTML : '';  // OCR 추천 후보 버튼
      item.manualChips = li.querySelector('.manual-candidates').innerHTML.trim();  // 직접 입력 추천 후보

      return item;
    });

    try {
      sessionStorage.setItem(DRAFT_KEY, JSON.stringify({
        purchase_date: purchaseInput.value,
        items: items
      }));
    } catch (error) {
      console.warn('임시 저장 실패:', error);
    }
  }

  function buildRow(item) {
    const li = template.content.firstElementChild.cloneNode(true);

    DRAFT_FIELDS.forEach(function (field) {
      li.querySelector('[name=' + field + ']').value = item[field];
    });

    if (item.raw_product_name) {
      const raw = document.createElement('p');
      raw.className = 'sub';
      raw.textContent = '원본 상품명: ' + item.raw_product_name;
      li.querySelector('.item-head').after(raw);
    }

    if (item.chips) {
      li.querySelector('.manual-candidates').insertAdjacentHTML('beforebegin', item.chips);
    }

    if (item.manualChips) {
      const area = li.querySelector('.manual-candidates');
      area.innerHTML = item.manualChips;
      area.style.display = 'flex';
    }

    // 배지, 확인 체크박스 상태 되살리기
    li.dataset.low = item.low;
    li.classList.toggle('needs-check', item.low === '1');
    setQuantityBasis(li, item.quantity_basis);

    if (item.low === '1' && !li.querySelector('.confirm-box')) {
      const label = document.createElement('label');
      label.className = 'confirm';
      label.innerHTML = '<input type="checkbox" class="confirm-box"> 재료명과 수량이 맞는지 확인했어요';
      li.appendChild(label);
    }

    setConfirmed(li, item.confirmed === '1');

    validateQuantity(li.querySelector('[name=quantity]'));

    return li;
  }

  function restoreDraft() {
    let draft;

    try {
      draft = JSON.parse(sessionStorage.getItem(DRAFT_KEY));
    } catch (error) {
      console.warn('임시 저장 불러오기 실패:', error);
      return;
    }

    if (!draft || !Array.isArray(draft.items)) return;

    purchaseInput.value = draft.purchase_date;
    list.replaceChildren(...draft.items.map(buildRow));
  }

  function addRow() {
    const li = template.content.firstElementChild.cloneNode(true);
    list.appendChild(li);
    li.querySelector('[name=name]').focus();
    refresh();
  }

  list.addEventListener('input', function (e) {
    const li = e.target.closest('.item');

    if (!li) return;

    if (e.target.name === 'quantity') {
      validateQuantity(e.target);
    }

    if (e.target.name === 'name') {
      invalidateNormalization(li);
    }

    refresh();
});

  list.addEventListener('change', function (e) {
    const li = e.target.closest('.item');

    if (!li) return;

    const basis = li.querySelector('[name=quantity_basis]').value;

    if (e.target.classList.contains('confirm-box')) {

      setConfirmed(li, e.target.checked);

    } else if (
      e.target.name === 'quantity' ||
      e.target.name === 'unit'
    ) {

      setQuantityBasis(li, 'manual');

      if (li.dataset.low === '1') {
        setConfirmed(li, true);
      }

    } else if (e.target.name === 'name') {

      if (
        basis === 'package_reference' ||
        basis === 'purchase_count'
      ) {
        setConfirmed(li, false);

      } else if (li.dataset.low === '1') {
        setConfirmed(li, true);
      }
    }

    if (e.target.name === 'name') {
      normalizeManualInput(li);
    }

    refresh();
  });

  list.addEventListener('click', function (e) {
    const li = e.target.closest('.item');

    if (!li) return;

    if (e.target.classList.contains('remove')) {

      invalidateNormalization(li);
      li.remove();

    } else if (e.target.classList.contains('chip')) {

      const button = e.target;

      invalidateNormalization(li);

      li.querySelector('[name=name]').value =
        button.dataset.name;

      if (button.dataset.candidateType !== 'manual') {

        const quantityInput = li.querySelector('[name=quantity]');

        quantityInput.value = button.dataset.quantity;

        validateQuantity(quantityInput);

        li.querySelector('[name=unit]').value =
          button.dataset.unit;

        setQuantityBasis(
          li,
          button.dataset.quantityBasis || 'unknown'
        );
      }

      setConfirmed(li, false);

    } else {
      return;
    }

    refresh();
  });

  document.getElementById('add-row').addEventListener('click', addRow);

  // 위의 처리가 끝난 뒤 저장되도록 기존 이벤트보다 뒤에 등록
  form.addEventListener('input', saveDraft);
  form.addEventListener('change', saveDraft);
  list.addEventListener('click', saveDraft);  // 품목 삭제, 추천 후보 선택
  document.getElementById('add-row').addEventListener('click', saveDraft);

  form.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter') return;

    if (e.isComposing || e.keyCode === 229) return;

    if (e.target.tagName === 'INPUT' &&
        e.target.type !== 'checkbox') {
      e.preventDefault();

      if (e.target.name === 'name') {
        e.target.blur();
      }
    }
  });

  form.addEventListener('submit', function (e) {
    const active = document.activeElement;

    if (active && active.name === 'name' && list.contains(active)) {
      active.blur();
    }

    const quantityInputs =
      list.querySelectorAll('[name=quantity]');

    let quantitiesValid = true;

    for (const input of quantityInputs) {
      if (!validateQuantity(input)) {
        quantitiesValid = false;
      }
    }

    if (!quantitiesValid) {
      e.preventDefault();
      form.reportValidity();
      return;
    }

    if (
      pendingCount() > 0 ||
      normalizingRows.size > 0 ||
      list.querySelectorAll('.item').length === 0
    ) {
      e.preventDefault();
      refresh();
    }
  });

    restoreDraft();
  if (list.querySelectorAll('.item').length === 0) addRow();
  refresh();
})();