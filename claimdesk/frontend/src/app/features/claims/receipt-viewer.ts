import { Component, inject, OnDestroy } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { DomSanitizer } from '@angular/platform-browser';

export interface ViewerData {
  fileName: string;
  file: Blob;
}

// shows the bill photo or pdf so the reviewer can check it before approving
@Component({
  selector: 'app-receipt-viewer',
  imports: [MatButtonModule, MatDialogModule],
  template: `
    <h2 mat-dialog-title>{{ data.fileName }}</h2>
    <mat-dialog-content>
      @if (isPdf) {
        <iframe [src]="pdfUrl" title="Receipt PDF"></iframe>
      } @else {
        <img [src]="url" alt="Receipt photo" />
      }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <a mat-stroked-button [href]="url" [download]="data.fileName">Download</a>
      <button mat-flat-button mat-dialog-close type="button">Close</button>
    </mat-dialog-actions>
  `,
  styles: `
    img {
      display: block;
      max-width: 100%;
      max-height: 70vh;
      margin: 0 auto;
    }
    iframe {
      width: min(800px, 80vw);
      height: 70vh;
      border: 0;
    }
  `,
})
export class ReceiptViewer implements OnDestroy {
  data = inject<ViewerData>(MAT_DIALOG_DATA);
  isPdf = this.data.file.type === 'application/pdf';
  url = URL.createObjectURL(this.data.file);
  // the url is our own blob, made from the file the server checked
  pdfUrl = inject(DomSanitizer).bypassSecurityTrustResourceUrl(this.url);

  ngOnDestroy() {
    URL.revokeObjectURL(this.url);
  }
}
