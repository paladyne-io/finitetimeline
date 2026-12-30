/* Shared by both pages. The browser turns any picture it can show into a PNG no larger than the film. That also turns
   iPhone photos the right way up, and leaves out hidden details such as where a photo was taken. */
const LARGEST = 1920;

async function sendPicture(file) {
  const source = URL.createObjectURL(file), img = new Image();
  let blob;
  try {
    img.src = source;
    await img.decode();
    const scale = Math.min(1, LARGEST / Math.max(img.naturalWidth, img.naturalHeight)), canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
    const pen = canvas.getContext('2d');
    pen.imageSmoothingQuality = 'high';
    pen.drawImage(img, 0, 0, canvas.width, canvas.height);
    blob = await new Promise(done => canvas.toBlob(done, 'image/png'));
    if (!blob) throw new Error('no picture');
  } catch {
    throw new Error(`“${file.name}” could not be read as a picture. Try a PNG or JPEG file. Safari can also read iPhone photos (HEIC).`);
  } finally { URL.revokeObjectURL(source); }
  const res = await fetch('/api/picture', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: blob });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error);
  return { picture: data.picture, name: file.name, use: 'reference', about: '', url: URL.createObjectURL(blob) };
}

/* The switch between the two ways to use a picture. */
function useSwitch(item) {
  const box = document.createElement('span'), group = 'use-' + item.picture;
  box.className = 'use';
  box.setAttribute('role', 'radiogroup');
  box.setAttribute('aria-label', `How to use ${item.name}`);
  for (const [value, text, help] of [['reference', 'Reference', 'Claude draws its own version, in the style of the film'], ['prop', 'Prop', 'The picture itself appears in the film']]) {
    const label = document.createElement('label'), input = document.createElement('input');
    Object.assign(input, { type: 'radio', name: group, value, checked: item.use === value, onchange: () => { item.use = value; } });
    label.title = help;
    label.append(input, text);
    box.append(label);
  }
  return box;
}
