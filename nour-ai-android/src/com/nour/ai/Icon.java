package com.nour.ai;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.drawable.Drawable;

/** The few line icons of the chat screen, drawn so they look the same on every phone. */
final class Icon extends Drawable {
	static final int MENU = 0, PLUS = 1, WAVE = 2, SEND = 3, STOP = 4, NEW_CHAT = 5;

	private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
	private final int kind;

	Icon(int kind, int color) {
		this.kind = kind;
		paint.setColor(color);
		paint.setStrokeCap(Paint.Cap.ROUND);
	}

	@Override public void draw(Canvas c) {
		float size = Math.min(getBounds().width(), getBounds().height());
		float x = getBounds().exactCenterX(), y = getBounds().exactCenterY(), u = size / 24f;
		paint.setStrokeWidth(2f * u);
		paint.setStyle(Paint.Style.STROKE);
		if (kind == MENU) {
			c.drawLine(x - 8 * u, y - 3.5f * u, x + 8 * u, y - 3.5f * u, paint);
			c.drawLine(x - 8 * u, y + 3.5f * u, x + 3 * u, y + 3.5f * u, paint);
		} else if (kind == PLUS) {
			c.drawLine(x - 7 * u, y, x + 7 * u, y, paint);
			c.drawLine(x, y - 7 * u, x, y + 7 * u, paint);
		} else if (kind == WAVE) {
			float[] half = {2, 5, 8, 5, 2};
			for (int i = 0; i < half.length; i++)
				c.drawLine(x + (i - 2) * 3.6f * u, y - half[i] * u, x + (i - 2) * 3.6f * u, y + half[i] * u, paint);
		} else if (kind == SEND) {
			c.drawLine(x, y - 7 * u, x, y + 7 * u, paint);
			c.drawLine(x, y - 7 * u, x - 6 * u, y - u, paint);
			c.drawLine(x, y - 7 * u, x + 6 * u, y - u, paint);
		} else if (kind == STOP) {
			paint.setStyle(Paint.Style.FILL);
			c.drawRoundRect(x - 5 * u, y - 5 * u, x + 5 * u, y + 5 * u, u, u, paint);
		} else {
			c.drawRoundRect(x - 8 * u, y - 8 * u, x + 8 * u, y + 8 * u, 5 * u, 5 * u, paint);
			c.drawLine(x - 4 * u, y, x + 4 * u, y, paint);
			c.drawLine(x, y - 4 * u, x, y + 4 * u, paint);
		}
	}

	@Override public void setAlpha(int alpha) {
		paint.setAlpha(alpha);
	}

	@Override public void setColorFilter(ColorFilter filter) {
		paint.setColorFilter(filter);
	}

	@Override public int getOpacity() {
		return PixelFormat.TRANSLUCENT;
	}
}
