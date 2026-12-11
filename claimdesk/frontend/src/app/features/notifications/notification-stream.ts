import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { AppNotification } from '../../core/models';

@Injectable({ providedIn: 'root' })
export class NotificationStream {
  // EventSource can't send headers so the token has to go in the url
  open(token: string): Observable<AppNotification> {
    return new Observable((subscriber) => {
      // ngsw-bypass: the stream never goes through the service worker
      const source = new EventSource(
        `/api/notifications/stream?access_token=${token}&ngsw-bypass=true`,
      );
      source.addEventListener('notification', (event) => {
        subscriber.next(JSON.parse(event.data));
      });
      return () => source.close();
    });
  }
}
