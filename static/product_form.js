/*
  Mimosa product form: photos as simple tiles.
  Click or drop a photo on a tile; big photos are shrunk in the browser
  (Vercel refuses requests over ~4.5 MB), so any phone photo can be added.
*/
(function () {
    'use strict';

    var FIELDS = [
        { name: 'image', label: 'Главное фото', required: true },
        { name: 'image_2', label: 'Фото 2' },
        { name: 'image_3', label: 'Фото 3' }
    ];
    var MAX_SIDE = 2000;
    var QUALITY = 0.85;
    var SHRINK_ABOVE = 1.2 * 1024 * 1024;
    var REQUEST_LIMIT = 4.2 * 1024 * 1024;

    function el(tag, cls, text) {
        var node = document.createElement(tag);
        if (cls) node.className = cls;
        if (text) node.textContent = text;
        return node;
    }

    function loadImage(file) {
        return new Promise(function (resolve, reject) {
            var url = URL.createObjectURL(file);
            var img = new Image();
            img.onload = function () { resolve({ img: img, url: url }); };
            img.onerror = function () { URL.revokeObjectURL(url); reject(new Error('decode')); };
            img.src = url;
        });
    }

    function shrink(file) {
        return loadImage(file).then(function (loaded) {
            var img = loaded.img;
            var w = img.naturalWidth, h = img.naturalHeight;
            var scale = Math.min(1, MAX_SIDE / Math.max(w, h));
            if (scale === 1 && file.size <= SHRINK_ABOVE) {
                return { file: file, preview: loaded.url };
            }
            var canvas = document.createElement('canvas');
            canvas.width = Math.round(w * scale);
            canvas.height = Math.round(h * scale);
            var ctx = canvas.getContext('2d');
            ctx.fillStyle = '#fff';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
            return new Promise(function (resolve) {
                canvas.toBlob(function (blob) {
                    if (!blob || blob.size >= file.size) {
                        resolve({ file: file, preview: loaded.url });
                        return;
                    }
                    var name = (file.name || 'photo').replace(/\.[^.]+$/, '') + '.jpg';
                    var out = new File([blob], name, { type: 'image/jpeg', lastModified: Date.now() });
                    resolve({ file: out, preview: URL.createObjectURL(out) });
                }, 'image/jpeg', QUALITY);
            });
        });
    }

    function setFiles(input, file) {
        var dt = new DataTransfer();
        if (file) dt.items.add(file);
        input.files = dt.files;
    }

    function totalUploadSize(form) {
        var total = 0;
        Array.prototype.forEach.call(form.querySelectorAll('input[type=file]'), function (input) {
            Array.prototype.forEach.call(input.files || [], function (f) { total += f.size; });
        });
        return total;
    }

    function buildSlot(field, grid, notice) {
        var input = document.getElementById('id_' + field.name);
        if (!input) return null;
        var row = input.closest('.form-row') || input.parentElement;
        var link = row.querySelector('a[href]');
        var clear = document.getElementById(field.name + '-clear_id');
        var currentUrl = link ? link.getAttribute('href') : '';

        var slot = el('div', 'pf-slot');
        var tile = el('button', 'pf-tile');
        tile.type = 'button';
        var img = el('img', 'pf-tile__img');
        img.alt = '';
        var empty = el('span', 'pf-tile__empty');
        empty.appendChild(el('span', 'pf-tile__plus', '+'));
        empty.appendChild(el('span', 'pf-tile__hint', 'Добавить фото'));
        var busy = el('span', 'pf-tile__busy', 'Готовлю фото…');
        tile.appendChild(img);
        tile.appendChild(empty);
        tile.appendChild(busy);

        var caption = el('div', 'pf-slot__caption');
        caption.appendChild(el('span', 'pf-slot__label', field.label + (field.required ? ' *' : '')));
        var remove = el('button', 'pf-slot__remove', 'Убрать');
        remove.type = 'button';
        caption.appendChild(remove);

        slot.appendChild(tile);
        slot.appendChild(caption);
        input.classList.add('pf-native');
        slot.appendChild(input);
        if (clear) {
            clear.classList.add('pf-native');
            slot.appendChild(clear);
        }
        grid.appendChild(slot);
        row.classList.add('pf-moved');

        function show(url) {
            if (url) {
                img.src = url;
                slot.classList.add('has-photo');
            } else {
                img.removeAttribute('src');
                slot.classList.remove('has-photo');
            }
            remove.hidden = !(input.files.length || (!field.required && url));
        }

        function say(text) {
            notice.textContent = text || '';
            notice.hidden = !text;
        }

        function take(file) {
            if (!file) return;
            say('');
            slot.classList.add('is-busy');
            shrink(file).then(function (result) {
                setFiles(input, result.file);
                if (clear) clear.checked = false;
                show(result.preview);
            }, function () {
                // The browser can't read it (e.g. HEIC on Windows): send as is if it fits.
                if (file.size > 4 * 1024 * 1024) {
                    setFiles(input, null);
                    say('Это фото не получилось открыть в браузере (возможно, формат HEIC). ' +
                        'Сохраните его как JPG — на iPhone: Настройки → Камера → Форматы → «Наиболее совместимый».');
                    return;
                }
                setFiles(input, file);
                if (clear) clear.checked = false;
                show('');
                slot.classList.add('has-file');
                empty.lastChild.textContent = file.name;
            }).then(function () {
                slot.classList.remove('is-busy');
                if (totalUploadSize(input.form) > REQUEST_LIMIT) {
                    say('Фото вместе слишком тяжёлые для одной отправки. Сохраните товар с одним фото, ' +
                        'потом добавьте остальные.');
                }
            });
        }

        tile.addEventListener('click', function () { input.click(); });
        input.addEventListener('change', function () {
            if (input.files && input.files[0]) take(input.files[0]);
        });
        ['dragenter', 'dragover'].forEach(function (type) {
            tile.addEventListener(type, function (e) { e.preventDefault(); slot.classList.add('is-over'); });
        });
        ['dragleave', 'drop'].forEach(function (type) {
            tile.addEventListener(type, function (e) { e.preventDefault(); slot.classList.remove('is-over'); });
        });
        tile.addEventListener('drop', function (e) {
            var file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
            if (file) take(file);
        });
        remove.addEventListener('click', function () {
            slot.classList.remove('has-file');
            empty.lastChild.textContent = 'Добавить фото';
            if (input.files.length) {
                setFiles(input, null);
                if (clear) clear.checked = false;
                show(currentUrl);
            } else {
                if (clear) clear.checked = true;
                show('');
            }
        });

        show(currentUrl);
        return slot;
    }

    function init() {
        if (!document.body.classList.contains('studio-product')) return;
        var first = document.getElementById('id_image');
        if (!first) return;
        var firstRow = first.closest('.form-row') || first.parentElement;

        var notice = el('p', 'pf-notice');
        notice.hidden = true;
        var grid = el('div', 'pf-grid');
        firstRow.parentNode.insertBefore(grid, firstRow);
        grid.parentNode.insertBefore(notice, grid.nextSibling);

        FIELDS.forEach(function (field) { buildSlot(field, grid, notice); });

        var form = first.form;
        if (form) {
            form.addEventListener('submit', function () {
                Array.prototype.forEach.call(form.querySelectorAll('[type=submit]'), function (b) {
                    window.setTimeout(function () { b.disabled = true; }, 0);
                });
                document.body.classList.add('pf-saving');
            });
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
