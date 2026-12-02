import torch.nn.functional as F


class GradCam:
    def __init__(self, net, layer):
        self.net = net
        self.activations = None
        self.gradients = None
        layer.register_forward_hook(self._keep_activations)
        layer.register_full_backward_hook(self._keep_gradients)

    def _keep_activations(self, module, inputs, output):
        self.activations = output.detach()

    def _keep_gradients(self, module, grad_input, grad_output):
        self.gradients = grad_output[0].detach()

    def run(self, image_tensor, pick_class):
        self.net.zero_grad()
        logits = self.net(image_tensor)
        target = pick_class(logits.detach())
        logits[0, target].backward()

        weights = self.gradients.mean(dim=(2, 3), keepdim=True)
        cam = F.relu((weights * self.activations).sum(dim=1, keepdim=True))
        cam = F.interpolate(cam, size=image_tensor.shape[-2:], mode="bilinear", align_corners=False)[0, 0]
        cam -= cam.min()
        if cam.max() > 0:
            cam /= cam.max()
        return logits.detach()[0], target, cam.cpu().numpy()
