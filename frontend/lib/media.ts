// Dùng chung cho bước thử thiết bị và lúc quay video, để mức đo được đúng là mức sẽ ghi.
// Tự chỉnh âm lượng của Chrome che mất micro quá nhỏ và làm lệch đầu vào của eGeMAPS.
export const answerAudio: MediaTrackConstraints = {autoGainControl: false};
export const answerVideo: MediaTrackConstraints = {
  width: {ideal: 640, max: 1280}, height: {ideal: 480, max: 720}, frameRate: {max: 24},
};
