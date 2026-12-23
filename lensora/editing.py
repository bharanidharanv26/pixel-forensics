"""Local photo corrections, selective portrait enhancement and masked reconstruction."""
import cv2
import numpy as np
from PIL import Image

cv2.setNumThreads(3)


def selection(image, mask):
    alpha = cv2.resize(mask, image.shape[1::-1], interpolation=cv2.INTER_LINEAR)
    left,top,w,h = cv2.boundingRect(alpha)
    if not w:
        raise ValueError("Brush over the area you want to adjust.")
    pad = max(24, min(200,max(w,h)//2))
    box = np.s_[max(0,top-pad):top+h+pad,max(0,left-pad):left+w+pad]
    return image[box],alpha[box]


def repair(image, mask):
    """Combine a smooth interior fill with edge detail at the selection boundary."""
    if np.count_nonzero(mask) > mask.size*.45:
        raise ValueError("Brush a smaller area, covering up to 45% of the photo.")
    region,alpha = selection(image,mask)
    h,w = alpha.shape
    scale = min(1,960/max(w,h))
    small = cv2.resize(region,(max(1,round(w*scale)),max(1,round(h*scale))),interpolation=cv2.INTER_AREA)
    brush = cv2.resize(alpha,small.shape[1::-1],interpolation=cv2.INTER_AREA)
    brush = cv2.dilate(brush,np.ones((3,3),np.uint8))
    if np.all(brush):
        raise ValueError("Leave more background around the object.")
    fill = cv2.inpaint(small,brush,4,cv2.INPAINT_NS)
    distance = cv2.distanceTransform((brush>0).astype("uint8"),cv2.DIST_L2,3)
    weight = np.exp(-distance/7).astype("f")
    edge = cv2.inpaint(small,brush,3,cv2.INPAINT_TELEA)
    fill = cv2.blendLinear(edge,fill,weight,1-weight)
    patch = cv2.resize(fill,(w,h),interpolation=cv2.INTER_CUBIC)
    cv2.copyTo(patch,alpha,region)


def portrait(image,mask,strength):
    """Smooth small color variations while sharpening existing contours."""
    region,alpha = selection(image,mask)
    feather = cv2.GaussianBlur(alpha,(0,0),3)
    for start in range(0,len(region),512):
        end = min(start+512,len(region))
        lo = max(0,start-10)
        src = region[lo:end+10]
        base = cv2.bilateralFilter(src,7,22,3)
        detail = cv2.addWeighted(base,1.8,cv2.GaussianBlur(base,(0,0),1.6),-.8,0)
        patch = cv2.addWeighted(detail,.8,src,.2,0)[start-lo:end-lo]
        amount = np.minimum(feather[start:end],alpha[start:end]).astype("f")*(strength/255)
        target = region[start:end]
        target[:] = cv2.blendLinear(patch,target,amount,1-amount)


def adjust(rgb, mode, detail, lighting, color):
    ycc = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb)
    luma = ycc[:, :, 0].copy()
    if lighting:
        # A smooth curve lifts deep shadows and rolls off bright highlights.
        v = np.arange(256)/255
        curve = 255*(v + lighting*(.34-v)*v*(1-v)*.96)
        luma = cv2.LUT(luma, np.rint(curve).clip(0, 255).astype("uint8"))
    if mode == "restore":
        if detail:
            smooth = cv2.bilateralFilter(luma, 5, 18, 3)
            blur = cv2.GaussianBlur(smooth, (0, 0), 1.6)
            sharp = cv2.addWeighted(smooth, 1.85, blur, -.85, 0)
            luma = cv2.addWeighted(luma, 1-detail, sharp, detail, 0)
        if color:
            for channel in (1, 2):
                plane = ycc[:, :, channel]
                bias = np.clip(128-plane.mean(), -16, 16)
                plane[:] = cv2.addWeighted(plane, 1, plane, 0, bias*color)
    else:
        if detail:
            base = cv2.GaussianBlur(luma, (0, 0), 2.1)
            luma = cv2.addWeighted(luma, 1+.42*detail, base, -.42*detail, 0)
            rng = np.random.default_rng(20)
            for i in range(0, len(luma), 512):
                band = luma[i:i+512]
                noise = rng.standard_normal(band.shape, dtype=np.float32)
                band[:] = np.rint(band + noise*(detail*3.7)).clip(0, 255)
        if color:
            v = np.arange(256)-128
            curve = 128 + v*(1-.42*color*np.minimum(1, np.abs(v)/76))
            for channel in (1, 2):
                ycc[:, :, channel] = cv2.LUT(ycc[:, :, channel], curve.round().astype("uint8"))
    ycc[:, :, 0] = luma
    return cv2.cvtColor(ycc, cv2.COLOR_YCrCb2RGB)


def edit(photo, mode, detail, lighting, color, face, mask=None, portrait_mask=None):
    rgb = np.array(photo.convert("RGB"))
    if mask is not None:
        repair(rgb, mask)
    if detail or lighting or color:
        rgb = adjust(rgb, mode, detail/100, lighting/100, color/100)
    if face:
        if portrait_mask is None:
            raise ValueError("Brush over the face to refine it.")
        portrait(rgb,portrait_mask,face/100)
    result = Image.fromarray(rgb)
    if "A" in photo.getbands():
        result.putalpha(photo.getchannel("A"))
    return result
