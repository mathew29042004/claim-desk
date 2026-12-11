// checks for a bill before it is sent. used by the claim form and the claim page

const MAX_SIZE = 5 * 1024 * 1024;
const TYPES = ['application/pdf', 'image/png', 'image/jpeg'];
// for the accept attribute of the file picker
export const BILL_TYPES = 'application/pdf,image/png,image/jpeg,.pdf,.png,.jpg,.jpeg';
// a phone photo above 5 MB is drawn again with this as the longest side
const PHOTO_SIDE = 2000;

// gives back the file to send, or the error message to show.
// the server checks the real type again from the file itself
export async function checkBill(file: File): Promise<File | string> {
  if (!TYPES.includes(file.type)) {
    return 'Only PDF, PNG or JPEG files';
  }
  if (file.size > MAX_SIZE && file.type !== 'application/pdf') {
    const smaller = await shrinkPhoto(file);
    if (smaller) {
      file = smaller;
    }
  }
  if (file.size > MAX_SIZE) {
    return 'The file is bigger than 5 MB';
  }
  return file;
}

// draws the photo smaller and saves it as a jpeg. null if the browser can't do it
async function shrinkPhoto(file: File): Promise<File | null> {
  try {
    const image = await createImageBitmap(file);
    const scale = Math.min(1, PHOTO_SIDE / Math.max(image.width, image.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    canvas.getContext('2d')!.drawImage(image, 0, 0, canvas.width, canvas.height);

    // toBlob only takes a callback, so wrap it to be able to await it
    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, 'image/jpeg', 0.85);
    });
    if (!blob) {
      return null;
    }
    // bill.png -> bill.jpg
    const name = file.name.replace(/\.\w+$/, '') + '.jpg';
    return new File([blob], name, { type: 'image/jpeg' });
  } catch {
    return null;
  }
}
